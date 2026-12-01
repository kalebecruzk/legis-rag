from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from legisrag.collect import (
    HEADERS,
    Manifest,
    check_integrity,
    collect,
    fetch,
    load_manifest,
    sha256,
)
from tests.conftest import MINI

WHEN = datetime(2026, 12, 1, 12, 0, tzinfo=UTC)


def _client(handler: httpx.MockTransport) -> httpx.Client:
    return httpx.Client(transport=handler, headers=HEADERS)


def test_collect_writes_raw_and_manifest(tmp_path: Path, mini_raw: bytes) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=mini_raw)

    manifest = collect(tmp_path, [MINI], client=_client(httpx.MockTransport(handler)), now=WHEN)

    assert (tmp_path / "mini.html").read_bytes() == mini_raw
    entry = manifest.get("mini")
    assert entry.sha256 == sha256(mini_raw)
    assert entry.coletado_em == "2026-12-01T12:00:00Z"
    assert entry.ultima_norma_alteradora == "Lei nº 9.999, de 2021"
    assert "LegisRAG" in seen[0].headers["user-agent"]
    assert load_manifest(tmp_path / "manifest.json") == manifest
    assert check_integrity(tmp_path, manifest) == []


def test_fetch_retries_then_succeeds(mini_raw: bytes) -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] == 1:
            raise httpx.ConnectError("reset", request=request)
        return httpx.Response(200, content=mini_raw)

    response = fetch(MINI, _client(httpx.MockTransport(handler)), backoff=0)
    assert response.content == mini_raw
    assert calls["n"] == 2


def test_fetch_rejects_page_without_law() -> None:
    transport = httpx.MockTransport(
        lambda r: httpx.Response(200, content=b"<html>bloqueado</html>")
    )
    with pytest.raises(RuntimeError, match="MINI"):
        fetch(MINI, _client(transport), retries=2, backoff=0)


def test_fetch_http_error() -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(503))
    with pytest.raises(RuntimeError, match="Falha ao coletar"):
        fetch(MINI, _client(transport), retries=1)


def test_integrity_detects_tampering(tmp_path: Path, mini_raw: bytes) -> None:
    transport = httpx.MockTransport(lambda r: httpx.Response(200, content=mini_raw))
    manifest = collect(tmp_path, [MINI], client=_client(transport), now=WHEN)
    (tmp_path / "mini.html").write_bytes(mini_raw + b" ")
    assert check_integrity(tmp_path, manifest) == ["MINI: sha256 diverge do manifesto"]
    (tmp_path / "mini.html").unlink()
    assert check_integrity(tmp_path, manifest) == ["MINI: arquivo ausente (mini.html)"]


def test_manifest_get_unknown() -> None:
    with pytest.raises(KeyError):
        Manifest(leis=[]).get("x")


def test_committed_snapshots_match_manifest() -> None:
    raw = Path(__file__).resolve().parents[1] / "data" / "raw"
    assert check_integrity(raw, load_manifest(raw / "manifest.json")) == []


def test_partial_failure_keeps_previous_snapshots(tmp_path: Path, mini_raw: bytes) -> None:
    ok = httpx.MockTransport(lambda r: httpx.Response(200, content=mini_raw))
    manifest = collect(tmp_path, [MINI], client=_client(ok), now=WHEN)
    other = MINI.__class__(
        id="outra", sigla="OUTRA", nome="n", titulo_oficial="t", url="https://x/y.htm"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "x":
            return httpx.Response(503)
        return httpx.Response(200, content=mini_raw + b"<p>Art. 99. Novo.</p>")

    with pytest.raises(RuntimeError):
        collect(tmp_path, [MINI, other], client=_client(httpx.MockTransport(handler)), backoff=0)
    assert (tmp_path / "mini.html").read_bytes() == mini_raw
    assert load_manifest(tmp_path / "manifest.json") == manifest
