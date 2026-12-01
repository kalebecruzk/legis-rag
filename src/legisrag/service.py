"""Camada de aplicação: pergunta -> busca -> (geração validada | somente recuperação)."""

from __future__ import annotations

import logging
import os
from enum import StrEnum

from pydantic import BaseModel, Field

from legisrag import config
from legisrag.embeddings import make_embedder
from legisrag.guard import validate_answer
from legisrag.index import check_fresh, load_index
from legisrag.llm import LLM, LLMConfigError, LLMError, make_llm
from legisrag.models import HistoricoDispositivo, Lei
from legisrag.prompting import SYSTEM_PROMPT, build_user_prompt
from legisrag.retrieval import HybridRetriever, SearchResult, make_reranker
from legisrag.versions import HistoricoArtigo, article_history, load_leis

log = logging.getLogger(__name__)

AVISO = "Informação educativa, não é parecer jurídico."
SEM_BASE = (
    "Não encontrei base legal na LGPD, no Marco Civil da Internet ou no Código de Defesa do "
    "Consumidor para responder a essa pergunta."
)
MODO_RECUPERACAO = (
    "Modo somente recuperação: nenhum modelo de linguagem configurado. Abaixo estão os "
    "dispositivos legais mais relevantes, transcritos do texto oficial."
)
FALHA_LLM = (
    "O modelo de linguagem não respondeu. Abaixo estão os dispositivos legais mais relevantes, "
    "transcritos do texto oficial."
)
DESCARTADA = (
    "A resposta gerada não pôde ser comprovada pelos dispositivos encontrados e foi descartada "
    "({motivo}). Por segurança, não há resposta para esta pergunta."
)


class Status(StrEnum):
    OK = "ok"
    SEM_BASE_LEGAL = "sem_base_legal"


class Modo(StrEnum):
    SOMENTE_RECUPERACAO = "somente_recuperacao"
    GERACAO = "geracao"


class Citacao(BaseModel):
    numero: int
    citacao: str
    lei: str
    artigo: str
    dispositivo: str
    texto: str
    url: str
    alterado: bool
    relevancia: float
    citado_na_resposta: bool = False
    historico: list[HistoricoDispositivo] = Field(default_factory=list)


class Resposta(BaseModel):
    pergunta: str
    status: Status
    modo: Modo
    mensagem: str
    resposta: str | None = None
    modelo: str | None = None
    citacoes: list[Citacao] = Field(default_factory=list)
    aviso: str = AVISO
    diagnostico: dict[str, float | str] = Field(default_factory=dict)


def to_citacoes(result: SearchResult, citados: set[int] | None = None) -> list[Citacao]:
    citados = citados or set()
    return [
        Citacao(
            numero=i,
            citacao=h.chunk.citacao,
            lei=h.chunk.sigla,
            artigo=h.chunk.artigo,
            dispositivo=h.chunk.dispositivo,
            texto=h.chunk.texto,
            url=h.chunk.url,
            alterado=h.chunk.alterado,
            relevancia=round(h.score, 4),
            citado_na_resposta=i in citados,
            historico=h.chunk.historico,
        )
        for i, h in enumerate(result.hits, start=1)
    ]


class AnswerService:
    def __init__(
        self,
        retriever: HybridRetriever,
        llm: LLM | None = None,
        k: int = 5,
        leis: dict[str, Lei] | None = None,
        aviso_config: str | None = None,
    ) -> None:
        self.retriever = retriever
        self.llm = llm
        self.k = k
        self.leis = leis or {}
        self.aviso_config = aviso_config

    def search(self, pergunta: str, k: int | None = None) -> SearchResult:
        return self.retriever.search(pergunta, k=k or self.k)

    def historico(self, lei_id: str, artigo: str) -> HistoricoArtigo:
        lei = self.leis.get(lei_id.lower())
        if lei is None:
            raise KeyError(f"Lei desconhecida: {lei_id}")
        return article_history(lei, artigo)

    def ask(self, pergunta: str, k: int | None = None) -> Resposta:
        result = self.search(pergunta, k)
        ev = result.evidence
        diag: dict[str, float | str] = {
            "melhor_similaridade": round(ev.melhor_similaridade, 4),
            "melhor_bm25": round(ev.melhor_bm25, 4),
            "motivo": ev.motivo,
        }
        if self.aviso_config:
            diag["configuracao_llm"] = self.aviso_config
        if not ev.suficiente:
            return self._refuse(pergunta, SEM_BASE, diag, Modo.SOMENTE_RECUPERACAO)
        if self.llm is None:
            return self._retrieval_only(pergunta, result, MODO_RECUPERACAO, diag)

        trechos = [h.chunk for h in result.hits]
        try:
            texto = self.llm.complete(SYSTEM_PROMPT, build_user_prompt(pergunta, trechos))
        except LLMError as exc:
            log.warning("LLM falhou: %s", exc)
            diag["erro_llm"] = str(exc)
            return self._retrieval_only(pergunta, result, FALHA_LLM, diag)

        guard = validate_answer(texto, trechos)
        diag["validacao"] = guard.motivo
        if guard.recusa_do_modelo:
            return self._refuse(pergunta, SEM_BASE, diag, Modo.GERACAO, self.llm.name)
        if not guard.aceita:
            mensagem = DESCARTADA.format(motivo=guard.motivo)
            return self._refuse(pergunta, mensagem, diag, Modo.GERACAO, self.llm.name)
        return Resposta(
            pergunta=pergunta,
            status=Status.OK,
            modo=Modo.GERACAO,
            mensagem="Resposta gerada a partir dos dispositivos citados.",
            resposta=texto.strip(),
            modelo=self.llm.name,
            citacoes=to_citacoes(result, set(guard.citados)),
            diagnostico=diag,
        )

    @staticmethod
    def _refuse(
        pergunta: str,
        mensagem: str,
        diag: dict[str, float | str],
        modo: Modo,
        modelo: str | None = None,
    ) -> Resposta:
        return Resposta(
            pergunta=pergunta,
            status=Status.SEM_BASE_LEGAL,
            modo=modo,
            mensagem=mensagem,
            modelo=modelo,
            diagnostico=diag,
        )

    @staticmethod
    def _retrieval_only(
        pergunta: str, result: SearchResult, mensagem: str, diag: dict[str, float | str]
    ) -> Resposta:
        return Resposta(
            pergunta=pergunta,
            status=Status.OK,
            modo=Modo.SOMENTE_RECUPERACAO,
            mensagem=mensagem,
            citacoes=to_citacoes(result),
            diagnostico=diag,
        )


def configured_llm() -> tuple[LLM | None, str | None]:
    """LLM do ambiente; configuração incompleta cai para o modo somente recuperação."""
    try:
        return make_llm(), None
    except LLMConfigError as exc:
        log.warning("LLM desativado: %s", exc)
        return None, f"LLM desativado: {exc}"


def build_service() -> AnswerService:  # pragma: no cover - carrega modelo real
    index = load_index(config.index_dir())
    check_fresh(index, config.processed_dir() / "chunks.jsonl")
    # Sem LEGISRAG_EMBEDDING_MODEL, usa o modelo do índice; se definido e diferente, o
    # HybridRetriever recusa o índice com uma mensagem clara.
    embedder = make_embedder(
        os.environ.get("LEGISRAG_EMBEDDING_MODEL") or index.meta.embedding_model
    )
    llm, aviso = configured_llm()
    return AnswerService(
        HybridRetriever(index, embedder, make_reranker()),
        llm=llm,
        leis=load_leis(config.processed_dir()),
        aviso_config=aviso,
    )
