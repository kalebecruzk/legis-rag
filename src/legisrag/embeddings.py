"""Embeddings locais, sem chave de API.

Padrão: ``intfloat/multilingual-e5-small`` (ONNX via fastembed, 384 dimensões). Em testes e
no CI sem rede usamos ``HashEmbedder``, determinístico e sem download.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from typing import Protocol

from legisrag import config
from legisrag.tokenize import tokenize

DEFAULT_MODEL = "intfloat/multilingual-e5-small"


class Embedder(Protocol):
    name: str
    dim: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _normalize(vec: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class HashEmbedder:
    """Saco de radicais com hashing: ruim para semântica, ótimo para testes reprodutíveis."""

    def __init__(self, dim: int = 256) -> None:
        self.dim = dim
        self.name = f"hash-{dim}"

    def _embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for token in tokenize(text):
            digest = hashlib.blake2b(token.encode(), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            vec[idx] += 1.0 if digest[4] % 2 == 0 else -1.0
        return _normalize(vec)

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FastEmbedEmbedder:  # pragma: no cover - exige download do modelo; coberto no job "Busca"
    """Modelo ONNX local. Os prefixos "query:"/"passage:" são exigidos pela família E5."""

    def __init__(self, model: str = DEFAULT_MODEL) -> None:
        from fastembed import TextEmbedding  # noqa: PLC0415 - dependência pesada, carga sob demanda
        from fastembed.common.model_description import (  # noqa: PLC0415
            ModelSource,
            PoolingType,
        )

        if model == DEFAULT_MODEL and model not in {
            m["model"] for m in TextEmbedding.list_supported_models()
        }:
            TextEmbedding.add_custom_model(
                model=DEFAULT_MODEL,
                pooling=PoolingType.MEAN,
                normalization=True,
                sources=ModelSource(hf=DEFAULT_MODEL),
                dim=384,
                model_file="onnx/model.onnx",
            )
        self.name = model
        self._e5 = "e5" in model.lower()
        self._model = TextEmbedding(model, cache_dir=str(config.model_cache_dir()))
        self.dim = len(self.embed_query("teste"))

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        prefix = "passage: " if self._e5 else ""
        return [v.tolist() for v in self._model.embed([prefix + t for t in texts], batch_size=32)]

    def embed_query(self, text: str) -> list[float]:
        prefix = "query: " if self._e5 else ""
        return [float(x) for x in next(iter(self._model.embed([prefix + text])))]


def make_embedder(name: str | None = None) -> Embedder:
    """``LEGISRAG_EMBEDDING_MODEL``: nome do modelo fastembed ou ``hash`` (testes/offline)."""
    name = name or config.env_str("LEGISRAG_EMBEDDING_MODEL", DEFAULT_MODEL)
    if name.startswith("hash"):
        return HashEmbedder()
    return FastEmbedEmbedder(name)  # pragma: no cover
