from __future__ import annotations

import json
from pathlib import Path

import pytest

from legisrag.embeddings import HashEmbedder
from legisrag.index import corpus_hash, load_chunks, load_index
from legisrag.models import Chunk
from legisrag.retrieval import HybridRetriever, rrf_fuse


def test_rrf_fuse_rewards_agreement() -> None:
    scores = rrf_fuse([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["b"] == scores["a"]
    assert scores["c"] == pytest.approx(1 / 63)
    assert set(scores) == {"a", "b", "c", "d"}
    assert rrf_fuse([]) == {}


def test_index_roundtrip(hash_index: Path, real_chunks: list[Chunk]) -> None:
    index = load_index(hash_index)
    assert index.meta.trechos == len(real_chunks)
    assert index.meta.embedding_model == "hash-256"
    assert index.meta.corpus_sha256 == corpus_hash(real_chunks)
    assert len(index.chunks) == len(index.ids) == len(real_chunks)
    assert json.loads((hash_index / "ids.json").read_text())[0] == real_chunks[0].id


def test_load_index_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="make index"):
        load_index(tmp_path)


def test_load_chunks(tmp_path: Path, real_chunks: list[Chunk]) -> None:
    path = tmp_path / "chunks.jsonl"
    path.write_text("\n".join(c.model_dump_json() for c in real_chunks[:3]) + "\n\n")
    assert load_chunks(path) == real_chunks[:3]


@pytest.fixture(scope="module")
def retriever(hash_index: Path) -> HybridRetriever:
    # HashEmbedder não é semântico: o limiar vetorial é baixo e o BM25 faz o trabalho.
    return HybridRetriever(load_index(hash_index), HashEmbedder(), min_similarity=0.2, min_bm25=1.0)


@pytest.mark.parametrize(
    ("pergunta", "esperado"),
    [
        ("neutralidade de rede", "mci:art9:"),
        ("dado pessoal sensível origem racial convicção religiosa", "lgpd:art5:"),
        ("direito de arrependimento sete dias compra fora do estabelecimento", "cdc:art49:"),
    ],
)
def test_hybrid_search_finds_article(
    retriever: HybridRetriever, pergunta: str, esperado: str
) -> None:
    result = retriever.search(pergunta, k=5)
    assert len(result.hits) == 5
    assert any(h.chunk.id.startswith(esperado) for h in result.hits)
    assert result.evidence.suficiente
    top = result.hits[0]
    assert top.rrf == top.score > 0
    assert top.bm25_rank is not None or top.vector_rank is not None
    scores = [h.score for h in result.hits]
    assert scores == sorted(scores, reverse=True)


def test_refuses_without_lexical_evidence(retriever: HybridRetriever) -> None:
    result = retriever.search("alíquota icms paulo", k=5)
    assert not result.evidence.suficiente
    assert result.evidence.melhor_bm25 == 0.0
    assert "termo" in result.evidence.motivo


def test_refuses_when_semantically_distant(hash_index: Path) -> None:
    strict = HybridRetriever(load_index(hash_index), HashEmbedder(), min_similarity=0.99)
    result = strict.search("neutralidade de rede", k=3)
    assert not result.evidence.suficiente
    assert "não tratam" in result.evidence.motivo


def test_stopword_only_query(retriever: HybridRetriever) -> None:
    result = retriever.search("o que é?", k=3)
    assert not result.evidence.suficiente


def test_embedder_must_match_index(hash_index: Path) -> None:
    with pytest.raises(ValueError, match="make index"):
        HybridRetriever(load_index(hash_index), HashEmbedder(dim=32))


def test_thresholds_from_env(hash_index: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEGISRAG_MIN_SIMILARITY", "0.5")
    monkeypatch.setenv("LEGISRAG_MIN_BM25", "2.5")
    r = HybridRetriever(load_index(hash_index), HashEmbedder())
    assert (r.min_similarity, r.min_bm25) == (0.5, 2.5)
