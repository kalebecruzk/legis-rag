"""API HTTP (FastAPI)."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from legisrag import __version__
from legisrag.service import AVISO, AnswerService, Citacao, Resposta, to_citacoes
from legisrag.versions import HistoricoArtigo

MAX_PERGUNTA = 500


class Pergunta(BaseModel):
    pergunta: str = Field(min_length=3, max_length=MAX_PERGUNTA)
    k: int = Field(default=5, ge=1, le=20)


class Busca(BaseModel):
    pergunta: str
    resultados: list[Citacao]
    aviso: str = AVISO


def create_app(service_factory: Callable[[], AnswerService]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.service = service_factory()
        yield

    app = FastAPI(
        title="LegisRAG",
        version=__version__,
        description="Perguntas sobre LGPD, Marco Civil da Internet e CDC, com citação do "
        "artigo exato. " + AVISO,
        lifespan=lifespan,
    )

    def service(request: Request) -> AnswerService:
        svc: AnswerService | None = getattr(request.app.state, "service", None)
        if svc is None:  # pragma: no cover - só antes do lifespan
            raise HTTPException(503, "Serviço iniciando")
        return svc

    @app.get("/health")
    def health(request: Request) -> dict[str, str | int]:
        svc = service(request)
        meta = svc.retriever.index.meta
        return {
            "status": "ok",
            "trechos": meta.trechos,
            "embedding": meta.embedding_model,
            "llm": svc.llm.name if svc.llm else "nenhum (modo somente recuperação)",
        }

    @app.get("/search", response_model=Busca)
    def search(
        request: Request,
        q: Annotated[str, Query(min_length=3, max_length=MAX_PERGUNTA)],
        k: Annotated[int, Query(ge=1, le=20)] = 5,
    ) -> Busca:
        """Busca híbrida sem filtro de evidência: devolve os trechos mais relevantes."""
        result = service(request).search(q, k)
        return Busca(pergunta=q, resultados=to_citacoes(result))

    @app.get("/versoes/{lei}/{artigo}", response_model=HistoricoArtigo)
    def versoes(request: Request, lei: str, artigo: str) -> HistoricoArtigo:
        """Dispositivos alterados do artigo, com redações anteriores do Planalto e o diff."""
        try:
            return service(request).historico(lei, artigo)
        except KeyError as exc:
            raise HTTPException(404, str(exc).strip("'\"")) from exc

    @app.post("/ask", response_model=Resposta)
    def ask(request: Request, body: Pergunta) -> Resposta:
        """Pergunta com citações; recusa quando não há base legal suficiente."""
        return service(request).ask(body.pergunta, body.k)

    return app
