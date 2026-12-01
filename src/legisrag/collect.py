"""Coleta das páginas oficiais no Planalto e manifesto com data, hash e versão."""

from __future__ import annotations

import hashlib
import json
import time
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path

import httpx
from pydantic import BaseModel

from legisrag import __version__
from legisrag.parse import parse_law
from legisrag.sources import LAWS, LawSource

# O Planalto derruba conexões sem User-Agent identificável; nos identificamos honestamente.
USER_AGENT = (
    f"Mozilla/5.0 (compatible; LegisRAG/{__version__}; +https://github.com/kalebecruzk/legis-rag)"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}


class ManifestEntry(BaseModel):
    id: str
    sigla: str
    titulo_oficial: str
    url: str
    url_final: str
    coletado_em: str
    sha256: str
    bytes: int
    versao: str
    ultima_norma_alteradora: str | None


class Manifest(BaseModel):
    leis: list[ManifestEntry]

    def get(self, law_id: str) -> ManifestEntry:
        for entry in self.leis:
            if entry.id == law_id:
                return entry
        raise KeyError(law_id)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fetch(
    source: LawSource, client: httpx.Client, retries: int = 3, backoff: float = 2.0
) -> httpx.Response:
    last: Exception | None = None
    for attempt in range(retries):
        try:
            response = client.get(source.url)
            response.raise_for_status()
            if b"Art." not in response.content:
                raise ValueError(f"{source.sigla}: resposta sem texto de lei")
            return response
        except (httpx.HTTPError, ValueError) as exc:
            last = exc
            if attempt < retries - 1:
                time.sleep(backoff * (attempt + 1))
    raise RuntimeError(f"Falha ao coletar {source.sigla} ({source.url}): {last}") from last


def make_client() -> httpx.Client:
    return httpx.Client(headers=HEADERS, follow_redirects=True, timeout=60.0)


def build_entry(source: LawSource, raw: bytes, final_url: str, when: datetime) -> ManifestEntry:
    lei = parse_law(source, raw)
    ultima = lei.normas_alteradoras[-1].norma if lei.normas_alteradoras else None
    return ManifestEntry(
        id=source.id,
        sigla=source.sigla,
        titulo_oficial=source.titulo_oficial,
        url=source.url,
        url_final=final_url,
        coletado_em=when.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        sha256=sha256(raw),
        bytes=len(raw),
        versao=lei.versao,
        ultima_norma_alteradora=ultima,
    )


def collect(
    dest: Path,
    sources: Iterable[LawSource] = LAWS,
    client: httpx.Client | None = None,
    now: datetime | None = None,
    backoff: float = 2.0,
) -> Manifest:
    dest.mkdir(parents=True, exist_ok=True)
    own_client = client is None
    http = client or make_client()
    downloaded: list[tuple[LawSource, bytes, str]] = []
    try:
        # Baixa tudo antes de gravar: uma falha no meio não deixa snapshots e manifesto
        # dessincronizados.
        for source in sources:
            response = fetch(source, http, backoff=backoff)
            downloaded.append((source, response.content, str(response.url)))
    finally:
        if own_client:
            http.close()
    when = now or datetime.now(UTC)
    entries = [build_entry(source, raw, url, when) for source, raw, url in downloaded]
    for source, raw, _ in downloaded:
        (dest / source.raw_filename).write_bytes(raw)
    manifest = Manifest(leis=entries)
    write_manifest(manifest, dest / "manifest.json")
    return manifest


def write_manifest(manifest: Manifest, path: Path) -> None:
    path.write_text(
        json.dumps(manifest.model_dump(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def load_manifest(path: Path) -> Manifest:
    return Manifest.model_validate_json(path.read_text(encoding="utf-8"))


def check_integrity(raw_dir: Path, manifest: Manifest) -> list[str]:
    """Confere se cada arquivo bruto versionado bate com o hash registrado no manifesto."""
    errors = []
    for entry in manifest.leis:
        path = raw_dir / f"{entry.id}.html"
        if not path.exists():
            errors.append(f"{entry.sigla}: arquivo ausente ({path.name})")
        elif sha256(path.read_bytes()) != entry.sha256:
            errors.append(f"{entry.sigla}: sha256 diverge do manifesto")
    return errors
