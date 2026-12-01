"""Busca híbrida: BM25 + vetorial, fundidos por Reciprocal Rank Fusion, com reranking opcional."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol, cast

import numpy as np
from lancedb.query import LanceVectorQueryBuilder

from legisrag import config
from legisrag.embeddings import Embedder
from legisrag.index import LoadedIndex, document_text
from legisrag.models import Chunk
from legisrag.tokenize import tokenize

RRF_K = 60
CANDIDATES = 40
# Calibrados com multilingual-e5-small (ver ADR 0006); sobrescrevíveis por variável de ambiente.
DEFAULT_MIN_SIMILARITY = 0.855
DEFAULT_MIN_BM25 = 1.0


class Reranker(Protocol):
    name: str

    def score(self, query: str, documents: Sequence[str]) -> list[float]: ...


class FastEmbedReranker:  # pragma: no cover - exige download do modelo
    def __init__(self, model: str) -> None:
        from fastembed.rerank.cross_encoder import TextCrossEncoder  # noqa: PLC0415

        self.name = model
        self._model = TextCrossEncoder(model, cache_dir=str(config.model_cache_dir()))

    def score(self, query: str, documents: Sequence[str]) -> list[float]:
        return [float(s) for s in self._model.rerank(query, list(documents))]


def make_reranker(name: str | None = None) -> Reranker | None:
    """``LEGISRAG_RERANKER``: modelo cross-encoder do fastembed; vazio desliga (padrão)."""
    name = name if name is not None else config.env_str("LEGISRAG_RERANKER", "")
    return FastEmbedReranker(name) if name else None  # pragma: no cover


@dataclass(slots=True)
class Hit:
    chunk: Chunk
    score: float
    rrf: float
    vector_rank: int | None = None
    vector_similarity: float | None = None
    bm25_rank: int | None = None
    bm25_score: float | None = None
    rerank_score: float | None = None


@dataclass(slots=True)
class Evidence:
    suficiente: bool
    motivo: str
    melhor_similaridade: float
    melhor_bm25: float


@dataclass(slots=True)
class SearchResult:
    query: str
    hits: list[Hit]
    evidence: Evidence
    extras: dict[str, str] = field(default_factory=dict)


def rrf_fuse(rankings: Sequence[Sequence[str]], k: int = RRF_K) -> dict[str, float]:
    """Reciprocal Rank Fusion: soma 1 / (k + posição) de cada lista em que o item aparece."""
    scores: dict[str, float] = {}
    for ranking in rankings:
        for pos, item in enumerate(ranking, start=1):
            scores[item] = scores.get(item, 0.0) + 1.0 / (k + pos)
    return scores


class HybridRetriever:
    def __init__(
        self,
        index: LoadedIndex,
        embedder: Embedder,
        reranker: Reranker | None = None,
        min_similarity: float | None = None,
        min_bm25: float | None = None,
    ) -> None:
        if embedder.name != index.meta.embedding_model:
            raise ValueError(
                f"Índice criado com {index.meta.embedding_model!r}, "
                f"mas o embedder atual é {embedder.name!r}. Rode `make index`."
            )
        self.index = index
        self.embedder = embedder
        self.reranker = reranker
        self.min_similarity = (
            min_similarity
            if min_similarity is not None
            else config.env_float("LEGISRAG_MIN_SIMILARITY", DEFAULT_MIN_SIMILARITY)
        )
        self.min_bm25 = (
            min_bm25
            if min_bm25 is not None
            else config.env_float("LEGISRAG_MIN_BM25", DEFAULT_MIN_BM25)
        )

    def _bm25(self, query: str, n: int) -> list[tuple[str, float]]:
        tokens = tokenize(query)
        if not tokens:
            return []
        n = min(n, len(self.index.ids))
        docs, scores = self.index.bm25.retrieve([tokens], k=n, show_progress=False, n_threads=1)
        return [
            (self.index.ids[int(d)], float(s))
            for d, s in zip(np.asarray(docs)[0], np.asarray(scores)[0], strict=True)
            if s > 0
        ]

    def _vector(self, query: str, n: int) -> list[tuple[str, float]]:
        vec = self.embedder.embed_query(query)
        builder = cast(LanceVectorQueryBuilder, self.index.table.search(vec))
        rows = builder.distance_type("cosine").limit(n).select(["id"]).to_list()
        return [(str(r["id"]), 1.0 - float(r["_distance"])) for r in rows]

    def search(self, query: str, k: int = 5) -> SearchResult:
        bm25 = self._bm25(query, CANDIDATES)
        vector = self._vector(query, CANDIDATES)
        fused = rrf_fuse([[i for i, _ in bm25], [i for i, _ in vector]])
        bm25_info = {i: (pos, s) for pos, (i, s) in enumerate(bm25, start=1)}
        vec_info = {i: (pos, s) for pos, (i, s) in enumerate(vector, start=1)}

        hits = [
            Hit(
                chunk=self.index.chunks[i],
                score=score,
                rrf=score,
                vector_rank=vec_info[i][0] if i in vec_info else None,
                vector_similarity=vec_info[i][1] if i in vec_info else None,
                bm25_rank=bm25_info[i][0] if i in bm25_info else None,
                bm25_score=bm25_info[i][1] if i in bm25_info else None,
            )
            for i, score in fused.items()
        ]
        hits.sort(key=lambda h: h.rrf, reverse=True)

        if self.reranker is not None and hits:  # pragma: no cover - modelo real
            pool = hits[: max(k * 4, 20)]
            scores = self.reranker.score(query, [document_text(h.chunk) for h in pool])
            for hit, s in zip(pool, scores, strict=True):
                hit.rerank_score = s
                hit.score = s
            hits = sorted(pool, key=lambda h: h.score, reverse=True)

        evidence = self.assess(bm25, vector)
        return SearchResult(query=query, hits=hits[:k], evidence=evidence)

    def assess(self, bm25: list[tuple[str, float]], vector: list[tuple[str, float]]) -> Evidence:
        """Há base legal quando o melhor trecho é semanticamente próximo E há termos em comum."""
        best_sim = max((s for _, s in vector), default=0.0)
        best_bm25 = max((s for _, s in bm25), default=0.0)
        if best_bm25 < self.min_bm25:
            motivo = "nenhum termo relevante da pergunta aparece nos textos legais"
            return Evidence(False, motivo, best_sim, best_bm25)
        if best_sim < self.min_similarity:
            motivo = "os trechos mais próximos não tratam do assunto perguntado"
            return Evidence(False, motivo, best_sim, best_bm25)
        return Evidence(True, "evidência suficiente", best_sim, best_bm25)
