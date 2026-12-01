"""Camada de aplicação: perguntas -> resposta com citações (modo somente recuperação no M2)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from legisrag import config
from legisrag.embeddings import make_embedder
from legisrag.index import load_index
from legisrag.retrieval import HybridRetriever, SearchResult, make_reranker

AVISO = "Informação educativa, não é parecer jurídico."
SEM_BASE = (
    "Não encontrei base legal na LGPD, no Marco Civil da Internet ou no Código de Defesa do "
    "Consumidor para responder a essa pergunta."
)
MODO_RECUPERACAO = (
    "Modo somente recuperação: nenhum modelo de linguagem configurado. Abaixo estão os "
    "dispositivos legais mais relevantes, transcritos do texto oficial."
)


class Status(StrEnum):
    OK = "ok"
    SEM_BASE_LEGAL = "sem_base_legal"


class Modo(StrEnum):
    SOMENTE_RECUPERACAO = "somente_recuperacao"


class Citacao(BaseModel):
    citacao: str
    lei: str
    artigo: str
    dispositivo: str
    texto: str
    url: str
    alterado: bool
    relevancia: float


class Resposta(BaseModel):
    pergunta: str
    status: Status
    modo: Modo
    mensagem: str
    citacoes: list[Citacao] = Field(default_factory=list)
    aviso: str = AVISO
    diagnostico: dict[str, float | str] = Field(default_factory=dict)


def to_citacoes(result: SearchResult) -> list[Citacao]:
    return [
        Citacao(
            citacao=h.chunk.citacao,
            lei=h.chunk.sigla,
            artigo=h.chunk.artigo,
            dispositivo=h.chunk.dispositivo,
            texto=h.chunk.texto,
            url=h.chunk.url,
            alterado=h.chunk.alterado,
            relevancia=round(h.score, 4),
        )
        for h in result.hits
    ]


class RetrievalService:
    def __init__(self, retriever: HybridRetriever, k: int = 5) -> None:
        self.retriever = retriever
        self.k = k

    def search(self, pergunta: str, k: int | None = None) -> SearchResult:
        return self.retriever.search(pergunta, k=k or self.k)

    def ask(self, pergunta: str, k: int | None = None) -> Resposta:
        result = self.search(pergunta, k)
        ev = result.evidence
        diagnostico: dict[str, float | str] = {
            "melhor_similaridade": round(ev.melhor_similaridade, 4),
            "melhor_bm25": round(ev.melhor_bm25, 4),
            "motivo": ev.motivo,
        }
        if not ev.suficiente:
            return Resposta(
                pergunta=pergunta,
                status=Status.SEM_BASE_LEGAL,
                modo=Modo.SOMENTE_RECUPERACAO,
                mensagem=SEM_BASE,
                diagnostico=diagnostico,
            )
        return Resposta(
            pergunta=pergunta,
            status=Status.OK,
            modo=Modo.SOMENTE_RECUPERACAO,
            mensagem=MODO_RECUPERACAO,
            citacoes=to_citacoes(result),
            diagnostico=diagnostico,
        )


def build_service() -> RetrievalService:  # pragma: no cover - carrega modelo real
    index = load_index(config.index_dir())
    embedder = make_embedder(index.meta.embedding_model)
    return RetrievalService(HybridRetriever(index, embedder, make_reranker()))
