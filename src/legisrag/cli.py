"""Linha de comando: ``legisrag collect | ingest | sources``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from legisrag import config
from legisrag.collect import collect as collect_sources
from legisrag.collect import load_manifest
from legisrag.datasources import render
from legisrag.ingest import ingest as run_ingest
from legisrag.ingest import parse_all

app = typer.Typer(
    help="LegisRAG: legislação brasileira com citação do artigo exato.", no_args_is_help=True
)

DATA_SOURCES = config.PROJECT_ROOT / "DATA_SOURCES.md"


@app.command()
def collect() -> None:
    """Baixa novamente as leis do Planalto e atualiza data/raw/manifest.json."""
    manifest = collect_sources(config.raw_dir())
    for entry in manifest.leis:
        typer.echo(
            f"{entry.sigla}: {entry.bytes} bytes, sha256 {entry.sha256[:12]}… | {entry.versao}"
        )


@app.command()
def ingest() -> None:
    """Limpa, estrutura e divide as leis versionadas em data/raw (sem rede)."""
    result = run_ingest(config.raw_dir(), config.processed_dir())
    for lei in result.leis.values():
        total = len(lei.artigos)
        alterados = sum(a.alterado for a in lei.artigos)
        typer.echo(f"{lei.sigla}: {total} artigos ({alterados} com alterações)")
    typer.echo(f"Trechos de recuperação: {len(result.chunks)}")
    if result.divergencias:
        for d in result.divergencias:
            typer.echo(str(d), err=True)
        raise typer.Exit(code=1)
    typer.echo("Verificação contra a fonte: OK")


@app.command()
def sources(
    check: Annotated[
        bool, typer.Option(help="Falha se DATA_SOURCES.md estiver desatualizado.")
    ] = False,
    output: Annotated[Path, typer.Option(help="Arquivo de saída.")] = DATA_SOURCES,
) -> None:
    """Gera DATA_SOURCES.md a partir do manifesto."""
    manifest = load_manifest(config.manifest_path())
    content = render(manifest, parse_all(config.raw_dir()))
    if check:
        current = output.read_text(encoding="utf-8") if output.exists() else ""
        if current != content:
            typer.echo(f"{output.name} desatualizado: rode `make sources`.", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"{output.name} em dia.")
        return
    output.write_text(content, encoding="utf-8")
    typer.echo(f"{output.name} atualizado.")
