from __future__ import annotations

import math
import os
from pathlib import Path

import pytest

from legisrag.config import load_dotenv
from legisrag.embeddings import HashEmbedder, make_embedder
from legisrag.tokenize import tokenize


def test_tokenize_folds_accents_stems_and_drops_stopwords() -> None:
    assert tokenize("Quais são os DADOS pessoais sensíveis?") == ["dad", "pesso", "sensiv"]


def test_tokenize_keeps_numbers_and_roman_numerals() -> None:
    assert tokenize("art. 5º, inciso XIX, da Lei 13.709") == ["5", "xix", "13", "709"]
    assert tokenize("???") == []


def test_hash_embedder_is_deterministic_and_normalized() -> None:
    emb = HashEmbedder(dim=64)
    a, b = emb.embed_documents(["dados pessoais", "dados pessoais"])
    assert a == b
    assert math.isclose(sum(x * x for x in a), 1.0)
    assert emb.embed_query("dados pessoais") == a
    assert emb.embed_query("") == [0.0] * 64


def test_make_embedder_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEGISRAG_EMBEDDING_MODEL", "hash")
    assert make_embedder().name == "hash-256"
    assert make_embedder("hash-256").dim == 256


def test_load_dotenv(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "# comentário\nexport LEGISRAG_T1='a b'\nLEGISRAG_T2=x  # nota\nLEGISRAG_T3=\nlixo\n"
        "LEGISRAG_T4=do_arquivo\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LEGISRAG_T4", "do_ambiente")
    for k in ("LEGISRAG_T1", "LEGISRAG_T2", "LEGISRAG_T3"):
        monkeypatch.delenv(k, raising=False)
    load_dotenv(env)
    assert os.environ["LEGISRAG_T1"] == "a b"
    assert os.environ["LEGISRAG_T2"] == "x"
    assert "LEGISRAG_T3" not in os.environ
    assert os.environ["LEGISRAG_T4"] == "do_ambiente"
    load_dotenv(tmp_path / "nao_existe")
