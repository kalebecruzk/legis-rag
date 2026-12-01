from __future__ import annotations

import json

import httpx
import pytest

from legisrag.llm import (
    AnthropicLLM,
    FakeLLM,
    LLMConfigError,
    LLMError,
    OpenAICompatibleLLM,
    make_llm,
)


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler)


def test_fake_llm_cites_first_document() -> None:
    llm = FakeLLM()
    user = '<documento id="1" citacao="X">\nArt. 1º Primeira frase. Segunda.\n</documento>'
    assert llm.complete("s", user) == "Segundo o trecho citado: Art. 1º Primeira frase. [1]"
    assert llm.complete("s", "sem documentos") == "SEM_BASE_LEGAL"
    assert len(llm.chamadas) == 2
    assert FakeLLM(resposta="fixa").complete("s", "u") == "fixa"


def test_openai_compatible_request_and_response() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok [1]"}}]})

    llm = OpenAICompatibleLLM(
        model="m",
        api_key="segredo",
        base_url="https://api.groq.com/openai/v1/",
        client=_client(httpx.MockTransport(handler)),
    )
    assert llm.complete("sistema", "usuário") == "ok [1]"
    req = seen[0]
    assert str(req.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert req.headers["authorization"] == "Bearer segredo"
    body = json.loads(req.content)
    assert body["temperature"] == 0
    assert body["messages"][0] == {"role": "system", "content": "sistema"}
    assert llm.name == "openai:m"
    assert "segredo" not in repr(llm)


def test_openai_without_key_sends_no_auth_header() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"choices": [{"message": {"content": "x"}}]})

    llm = OpenAICompatibleLLM(
        model="llama",
        base_url="http://localhost:11434/v1",
        client=_client(httpx.MockTransport(handler)),
    )
    llm.complete("s", "u")
    assert "authorization" not in seen[0].headers


def test_anthropic_request_and_response() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        content = [{"type": "text", "text": "resposta "}, {"type": "text", "text": "[1]"}]
        return httpx.Response(200, json={"content": content})

    llm = AnthropicLLM(model="claude", api_key="k", client=_client(httpx.MockTransport(handler)))
    assert llm.complete("sistema", "u") == "resposta [1]"
    req = seen[0]
    assert str(req.url) == "https://api.anthropic.com/v1/messages"
    assert req.headers["x-api-key"] == "k"
    assert json.loads(req.content)["system"] == "sistema"
    assert llm.name == "anthropic:claude"
    assert "'k'" not in repr(llm)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, json={"inesperado": True}),
        httpx.Response(200, content=b"nao e json"),
    ],
)
def test_provider_errors_become_llm_error(response: httpx.Response) -> None:
    transport = httpx.MockTransport(lambda r: response)
    with pytest.raises(LLMError):
        OpenAICompatibleLLM(model="m", api_key="k", client=_client(transport)).complete("s", "u")
    with pytest.raises(LLMError):
        AnthropicLLM(model="m", api_key="k", client=_client(transport)).complete("s", "u")


def test_network_error_becomes_llm_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timeout", request=request)

    with pytest.raises(LLMError, match="ConnectTimeout"):
        OpenAICompatibleLLM(
            model="m", api_key="k", client=_client(httpx.MockTransport(handler))
        ).complete("s", "u")


def test_make_llm_from_env() -> None:
    assert make_llm({}) is None
    assert make_llm({"LEGISRAG_LLM_PROVIDER": "none"}) is None
    assert isinstance(make_llm({"LEGISRAG_LLM_PROVIDER": "fake"}), FakeLLM)
    openai = make_llm(
        {"LEGISRAG_LLM_PROVIDER": "openai", "LEGISRAG_LLM_MODEL": "m", "OPENAI_API_KEY": "k"}
    )
    assert isinstance(openai, OpenAICompatibleLLM)
    ollama = make_llm(
        {
            "LEGISRAG_LLM_PROVIDER": "openai",
            "LEGISRAG_LLM_MODEL": "m",
            "LEGISRAG_LLM_BASE_URL": "http://localhost:11434/v1",
            "OPENAI_API_KEY": "chave-da-openai",
        }
    )
    assert isinstance(ollama, OpenAICompatibleLLM)
    assert ollama.api_key is None  # a chave da OpenAI nunca vai para outro servidor
    anthropic = make_llm(
        {"LEGISRAG_LLM_PROVIDER": "anthropic", "LEGISRAG_LLM_MODEL": "m", "ANTHROPIC_API_KEY": "k"}
    )
    assert isinstance(anthropic, AnthropicLLM)


@pytest.mark.parametrize(
    ("env", "msg"),
    [
        ({"LEGISRAG_LLM_PROVIDER": "openai"}, "LEGISRAG_LLM_MODEL"),
        ({"LEGISRAG_LLM_PROVIDER": "openai", "LEGISRAG_LLM_MODEL": "m"}, "OPENAI_API_KEY"),
        ({"LEGISRAG_LLM_PROVIDER": "anthropic", "LEGISRAG_LLM_MODEL": "m"}, "ANTHROPIC_API_KEY"),
        ({"LEGISRAG_LLM_PROVIDER": "outro", "LEGISRAG_LLM_MODEL": "m"}, "desconhecido"),
    ],
)
def test_make_llm_config_errors(env: dict[str, str], msg: str) -> None:
    with pytest.raises(LLMConfigError, match=msg):
        make_llm(env)
