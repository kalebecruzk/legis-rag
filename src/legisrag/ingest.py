"""Pipeline offline: HTML versionado -> árvore estruturada -> trechos de recuperação."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from legisrag.chunking import chunk_law
from legisrag.collect import check_integrity, load_manifest
from legisrag.models import Chunk, Lei
from legisrag.parse import parse_law
from legisrag.sources import LAWS
from legisrag.verify import Divergencia, verify_law


@dataclass(slots=True)
class IngestResult:
    leis: dict[str, Lei]
    chunks: list[Chunk]
    divergencias: list[Divergencia]


def parse_all(raw_dir: Path) -> dict[str, Lei]:
    return {law.id: parse_law(law, (raw_dir / law.raw_filename).read_bytes()) for law in LAWS}


def ingest(raw_dir: Path, out_dir: Path) -> IngestResult:
    manifest = load_manifest(raw_dir / "manifest.json")
    errors = check_integrity(raw_dir, manifest)
    if errors:
        raise RuntimeError("Integridade dos dados brutos: " + "; ".join(errors))

    leis = parse_all(raw_dir)
    divergencias: list[Divergencia] = []
    chunks: list[Chunk] = []
    for law in LAWS:
        lei = leis[law.id]
        divergencias.extend(verify_law(lei, (raw_dir / law.raw_filename).read_bytes()))
        chunks.extend(chunk_law(lei))

    if divergencias:
        # Mantém os últimos arquivos aprovados; as divergências voltam para diagnóstico.
        return IngestResult(leis=leis, chunks=chunks, divergencias=divergencias)

    out_dir.mkdir(parents=True, exist_ok=True)
    for lei in leis.values():
        (out_dir / f"{lei.id}.json").write_text(lei.model_dump_json(indent=1), encoding="utf-8")
    with (out_dir / "chunks.jsonl").open("w", encoding="utf-8") as fh:
        for chunk in chunks:
            fh.write(json.dumps(chunk.model_dump(), ensure_ascii=False) + "\n")
    return IngestResult(leis=leis, chunks=chunks, divergencias=divergencias)
