from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from legisrag import cli
from legisrag import ingest as ingest_mod
from legisrag.collect import Manifest, ManifestEntry
from legisrag.verify import Divergencia
from tests.conftest import RAW_DIR

runner = CliRunner()


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    shutil.copytree(RAW_DIR, tmp_path / "raw")
    monkeypatch.setenv("LEGISRAG_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LEGISRAG_EMBEDDING_MODEL", "hash")
    monkeypatch.delenv("LEGISRAG_LLM_PROVIDER", raising=False)
    return tmp_path


def test_ingest_writes_processed_files(data_dir: Path) -> None:
    result = runner.invoke(cli.app, ["ingest"])
    assert result.exit_code == 0, result.output
    assert "Verificação contra a fonte: OK" in result.output
    lines = (data_dir / "processed" / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) > 500
    assert json.loads(lines[0])["citacao"] == "LGPD, art. 1º, caput"
    assert (data_dir / "processed" / "lgpd.json").exists()


def test_ingest_fails_on_tampered_raw(data_dir: Path) -> None:
    path = data_dir / "raw" / "mci.html"
    path.write_bytes(path.read_bytes() + b"\n")
    result = runner.invoke(cli.app, ["ingest"])
    assert result.exit_code != 0
    assert "sha256" in str(result.exception)


def test_ingest_does_not_write_when_source_diverges(
    data_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        ingest_mod, "verify_law", lambda lei, raw: [Divergencia(lei.sigla, "Art. 1º", "x")]
    )
    result = runner.invoke(cli.app, ["ingest"])
    assert result.exit_code == 1
    assert "trecho ausente da fonte" in result.output
    assert not (data_dir / "processed").exists()


def test_sources_generate_and_check(data_dir: Path) -> None:
    out = data_dir / "DATA_SOURCES.md"
    assert runner.invoke(cli.app, ["sources", "--check", "--output", str(out)]).exit_code == 1
    assert runner.invoke(cli.app, ["sources", "--output", str(out)]).exit_code == 0
    text = out.read_text(encoding="utf-8")
    assert "Lei nº 13.709, de 14 de agosto de 2018" in text
    assert runner.invoke(cli.app, ["sources", "--check", "--output", str(out)]).exit_code == 0


def test_sources_check_detects_stale_manifest_version(data_dir: Path) -> None:
    out = data_dir / "DATA_SOURCES.md"
    assert runner.invoke(cli.app, ["sources", "--output", str(out)]).exit_code == 0
    manifest_path = data_dir / "raw" / "manifest.json"
    manifest = Manifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    manifest.leis[0].versao = "versão antiga"
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    result = runner.invoke(cli.app, ["sources", "--check", "--output", str(out)])
    assert result.exit_code == 1
    assert "manifest.json" in result.output


def test_committed_data_sources_is_up_to_date() -> None:
    result = runner.invoke(cli.app, ["sources", "--check"])
    assert result.exit_code == 0, result.output


def test_collect_command(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> None:
    fake = Manifest(
        leis=[
            ManifestEntry(
                id="x",
                sigla="X",
                titulo_oficial="t",
                url="u",
                url_final="u",
                coletado_em="2026-01-01T00:00:00Z",
                sha256="0" * 64,
                bytes=1,
                versao="v",
                ultima_norma_alteradora=None,
            )
        ]
    )
    monkeypatch.setattr(cli, "collect_sources", lambda dest: fake)
    result = runner.invoke(cli.app, ["collect"])
    assert result.exit_code == 0
    assert "X: 1 bytes" in result.output


def test_index_requires_chunks(data_dir: Path) -> None:
    result = runner.invoke(cli.app, ["index", "--model", "hash"])
    assert result.exit_code == 1
    assert "make ingest" in result.output


def test_index_se_preciso_uses_configured_dir_and_rebuilds_stale(
    data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom = tmp_path / "outro-indice"
    monkeypatch.setenv("LEGISRAG_INDEX_DIR", str(custom))
    (data_dir / "index").mkdir(parents=True, exist_ok=True)
    (data_dir / "index" / "meta.json").write_text("{}", encoding="utf-8")
    first = runner.invoke(cli.app, ["index", "--model", "hash", "--se-preciso"])
    assert first.exit_code == 0, first.output
    assert "Índice criado" in first.output and (custom / "meta.json").exists()
    again = runner.invoke(cli.app, ["index", "--model", "hash", "--se-preciso"])
    assert again.exit_code == 0 and "Índice atualizado" in again.output

    meta = custom / "meta.json"
    meta.write_text(
        meta.read_text(encoding="utf-8").replace('"corpus_sha256": "', '"corpus_sha256": "x'),
        encoding="utf-8",
    )
    stale = runner.invoke(cli.app, ["index", "--model", "hash", "--se-preciso"])
    assert stale.exit_code == 0 and "Índice criado" in stale.output


def test_index_and_ask(data_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LEGISRAG_MIN_SIMILARITY", "0.2")
    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0
    result = runner.invoke(cli.app, ["index", "--model", "hash"])
    assert result.exit_code == 0, result.output
    assert "embeddings hash-256" in result.output
    assert (data_dir / "index" / "meta.json").exists()

    ok = runner.invoke(cli.app, ["ask", "neutralidade de rede", "--k", "2"])
    assert ok.exit_code == 0, ok.output
    assert "MCI, art. 9º" in ok.output
    assert "Informação educativa, não é parecer jurídico." in ok.output

    refused = runner.invoke(cli.app, ["ask", "alíquota icms paulo"])
    assert "Não encontrei base legal" in refused.output


def test_versoes_command(data_dir: Path) -> None:
    assert runner.invoke(cli.app, ["versoes", "lgpd", "5"]).exit_code == 1
    assert runner.invoke(cli.app, ["ingest"]).exit_code == 0
    result = runner.invoke(cli.app, ["versoes", "lgpd", "5"])
    assert result.exit_code == 0, result.output
    assert "LGPD, art. 5º, XIX" in result.output
    assert "Anterior 1:" in result.output
    assert "sem alterações" in runner.invoke(cli.app, ["versoes", "mci", "9"]).output
    assert runner.invoke(cli.app, ["versoes", "lgpd", "999"]).exit_code == 1
