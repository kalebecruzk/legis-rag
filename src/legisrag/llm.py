"""Interface plugável de LLM. Provedor escolhido por variável de ambiente; sem provedor, o
sistema funciona em modo somente recuperação.

- ``LEGISRAG_LLM_PROVIDER``: ``openai`` (qualquer API compatível: OpenAI, Groq, OpenRouter,
  Ollama...), ``anthropic`` ou ``fake`` (testes). Vazio = sem LLM.
- ``LEGISRAG_LLM_MODEL``: nome do modelo (obrigatório para provedores reais).
- ``LEGISRAG_LLM_API_KEY`` (ou ``OPENAI_API_KEY`` / ``ANTHROPIC_API_KEY``): nunca vai para o código.
- ``LEGISRAG_LLM_BASE_URL``: URL base de APIs compatíveis com OpenAI.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Protocol

import httpx

TIMEOUT = 60.0


class LLMError(RuntimeError):
    """Falha ao chamar o provedor (rede, HTTP, resposta inesperada)."""


class LLMConfigError(ValueError):
    """Provedor escolhido, mas configuração incompleta."""


class LLM(Protocol):
    @property
    def name(self) -> str: ...

    def complete(self, system: str, user: str) -> str: ...


@dataclass
class FakeLLM:
    """LLM falso e determinístico: cita o primeiro trecho, ou responde algo fixo nos testes."""

    resposta: str | None = None
    name: str = "fake"
    chamadas: list[tuple[str, str]] = field(default_factory=list)

    def complete(self, system: str, user: str) -> str:
        self.chamadas.append((system, user))
        if self.resposta is not None:
            return self.resposta
        match = re.search(r'<documento id="1"[^>]*>\s*(.+?)\s*</documento>', user, re.S)
        if not match:
            return "SEM_BASE_LEGAL"
        primeira = re.split(r"(?<=[a-zà-úç]{3}[.;:])\s", match.group(1).strip(), maxsplit=1)[0]
        return f"Segundo o trecho citado: {primeira} [1]"


def _post(
    client: httpx.Client, url: str, headers: dict[str, str], body: dict[str, object]
) -> object:
    try:
        response = client.post(url, headers=headers, json=body)
        response.raise_for_status()
        return response.json()
    except httpx.HTTPStatusError as exc:
        raise LLMError(f"HTTP {exc.response.status_code} do provedor de LLM") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise LLMError(f"Falha ao chamar o provedor de LLM: {type(exc).__name__}") from exc


@dataclass
class OpenAICompatibleLLM:
    model: str
    api_key: str | None = field(default=None, repr=False)
    base_url: str = "https://api.openai.com/v1"
    client: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=TIMEOUT), repr=False)

    @property
    def name(self) -> str:
        return f"openai:{self.model}"

    def complete(self, system: str, user: str) -> str:
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body: dict[str, object] = {
            "model": self.model,
            "temperature": 0,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        data = _post(self.client, f"{self.base_url.rstrip('/')}/chat/completions", headers, body)
        try:
            return str(data["choices"][0]["message"]["content"])  # type: ignore[index]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("Resposta inesperada do provedor compatível com OpenAI") from exc


@dataclass
class AnthropicLLM:
    model: str
    api_key: str = field(repr=False)
    base_url: str = "https://api.anthropic.com/v1"
    client: httpx.Client = field(default_factory=lambda: httpx.Client(timeout=TIMEOUT), repr=False)

    @property
    def name(self) -> str:
        return f"anthropic:{self.model}"

    def complete(self, system: str, user: str) -> str:
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        body: dict[str, object] = {
            "model": self.model,
            "max_tokens": 1024,
            "temperature": 0,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        }
        data = _post(self.client, f"{self.base_url.rstrip('/')}/messages", headers, body)
        try:
            blocks = data["content"]  # type: ignore[index]
            return "".join(b["text"] for b in blocks if b.get("type") == "text")
        except (KeyError, TypeError) as exc:
            raise LLMError("Resposta inesperada da API da Anthropic") from exc


def make_llm(env: dict[str, str] | None = None) -> LLM | None:
    """Cria o LLM configurado no ambiente, ou None (modo somente recuperação)."""
    env = dict(os.environ) if env is None else env
    provider = env.get("LEGISRAG_LLM_PROVIDER", "").strip().lower()
    if provider in {"", "none", "nenhum"}:
        return None
    if provider == "fake":
        return FakeLLM()
    model = env.get("LEGISRAG_LLM_MODEL", "").strip()
    if not model:
        raise LLMConfigError("Defina LEGISRAG_LLM_MODEL para usar um provedor de LLM.")
    if provider == "openai":
        base = env.get("LEGISRAG_LLM_BASE_URL") or "https://api.openai.com/v1"
        # OPENAI_API_KEY só vale para a própria OpenAI: nunca é enviada a outro servidor.
        key = env.get("LEGISRAG_LLM_API_KEY") or (
            env.get("OPENAI_API_KEY") if "api.openai.com" in base else None
        )
        if not key and "api.openai.com" in base:
            raise LLMConfigError("Defina LEGISRAG_LLM_API_KEY (ou OPENAI_API_KEY).")
        return OpenAICompatibleLLM(model=model, api_key=key, base_url=base)
    if provider == "anthropic":
        key = env.get("LEGISRAG_LLM_API_KEY") or env.get("ANTHROPIC_API_KEY")
        if not key:
            raise LLMConfigError("Defina LEGISRAG_LLM_API_KEY (ou ANTHROPIC_API_KEY).")
        return AnthropicLLM(model=model, api_key=key)
    raise LLMConfigError(f"Provedor de LLM desconhecido: {provider!r} (use openai ou anthropic).")
