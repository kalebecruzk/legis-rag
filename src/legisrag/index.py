"""Indexação: tabela LanceDB (vetores + metadados) e índice BM25, ambos em disco, sem servidor."""

from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import bm25s
import lancedb
from pydantic import BaseModel

from legisrag.embeddings import Embedder
from legisrag.models import Chunk
from legisrag.tokenize import tokenize

TABLE = "trechos"


class IndexMeta(BaseModel):
    embedding_model: str
    dim: int
    trechos: int
    corpus_sha256: str
    criado_em: str


def load_chunks(path: Path) -> list[Chunk]:
    with path.open(encoding="utf-8") as fh:
        return [Chunk.model_validate_json(line) for line in fh if line.strip()]


def document_text(chunk: Chunk) -> str:
    """Texto indexado: contexto estrutural (lei, capítulo, artigo) + o dispositivo."""
    return f"{chunk.contexto}\n{chunk.citacao}\n{chunk.texto}"


def corpus_hash(chunks: list[Chunk]) -> str:
    h = hashlib.sha256()
    for chunk in chunks:
        h.update(chunk.model_dump_json().encode())
    return h.hexdigest()


def build_index(chunks: list[Chunk], embedder: Embedder, out_dir: Path) -> IndexMeta:
    """Grava o índice num diretório temporário e só troca pelo atual quando tudo deu certo."""
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{out_dir.name}-", dir=out_dir.parent))
    try:
        meta = _write_index(chunks, embedder, tmp)
        old = out_dir.with_name(f".{out_dir.name}-old")
        shutil.rmtree(old, ignore_errors=True)
        if out_dir.exists():
            out_dir.rename(old)
        try:
            tmp.rename(out_dir)
        except BaseException:
            if old.exists() and not out_dir.exists():
                old.rename(out_dir)
            raise
        shutil.rmtree(old, ignore_errors=True)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return meta


def _write_index(chunks: list[Chunk], embedder: Embedder, out_dir: Path) -> IndexMeta:
    docs = [document_text(c) for c in chunks]
    vectors = embedder.embed_documents(docs)
    rows = [
        {"id": c.id, "vector": v, "chunk": c.model_dump_json()}
        for c, v in zip(chunks, vectors, strict=True)
    ]
    db = lancedb.connect(str(out_dir / "lancedb"))
    db.create_table(TABLE, data=rows, mode="overwrite")

    bm25 = bm25s.BM25()
    bm25.index([tokenize(d) for d in docs], show_progress=False)
    bm25.save(str(out_dir / "bm25"))
    (out_dir / "ids.json").write_text(json.dumps([c.id for c in chunks]), encoding="utf-8")

    meta = IndexMeta(
        embedding_model=embedder.name,
        dim=embedder.dim,
        trechos=len(chunks),
        corpus_sha256=corpus_hash(chunks),
        criado_em=datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    (out_dir / "meta.json").write_text(meta.model_dump_json(indent=2), encoding="utf-8")
    return meta


@dataclass(slots=True)
class LoadedIndex:
    meta: IndexMeta
    chunks: dict[str, Chunk]
    ids: list[str]
    table: lancedb.table.Table
    bm25: bm25s.BM25


def check_fresh(index: LoadedIndex, chunks_path: Path) -> None:
    """Falha se o corpus processado mudou depois da indexação (evita citar redação antiga)."""
    if chunks_path.exists() and corpus_hash(load_chunks(chunks_path)) != index.meta.corpus_sha256:
        raise RuntimeError(
            "Índice desatualizado em relação a data/processed: rode `make ingest index`."
        )


def load_index(index_dir: Path) -> LoadedIndex:
    meta_path = index_dir / "meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Índice não encontrado em {index_dir}. Rode `make index`.")
    meta = IndexMeta.model_validate_json(meta_path.read_text(encoding="utf-8"))
    table = lancedb.connect(str(index_dir / "lancedb")).open_table(TABLE)
    rows = table.to_arrow().select(["id", "chunk"]).to_pylist()
    chunks = {r["id"]: Chunk.model_validate_json(r["chunk"]) for r in rows}
    ids = json.loads((index_dir / "ids.json").read_text(encoding="utf-8"))
    bm25 = bm25s.BM25.load(str(index_dir / "bm25"))
    return LoadedIndex(meta=meta, chunks=chunks, ids=ids, table=table, bm25=bm25)
