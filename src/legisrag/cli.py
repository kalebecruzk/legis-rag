"""Linha de comando: ``legisrag collect | ingest | sources``."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from legisrag import config
from legisrag.collect import collect as collect_sources
from legisrag.collect import load_manifest, write_manifest
from legisrag.datasources import render, sync_manifest
from legisrag.embeddings import make_embedder
from legisrag.index import build_index, load_chunks
from legisrag.ingest import ingest as run_ingest
from legisrag.ingest import parse_all
from legisrag.service import RetrievalService, Status, build_service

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
    """Gera DATA_SOURCES.md e atualiza a versão no manifesto a partir do texto coletado."""
    manifest = load_manifest(config.manifest_path())
    leis = parse_all(config.raw_dir())
    synced = sync_manifest(manifest, leis)
    content = render(synced, leis)
    if check:
        current = output.read_text(encoding="utf-8") if output.exists() else ""
        stale = [
            name
            for name, ok in (
                (output.name, current == content),
                ("manifest.json", synced == manifest),
            )
            if not ok
        ]
        if stale:
            typer.echo(f"{', '.join(stale)} desatualizado(s): rode `make sources`.", err=True)
            raise typer.Exit(code=1)
        typer.echo(f"{output.name} e manifest.json em dia.")
        return
    write_manifest(synced, config.manifest_path())
    output.write_text(content, encoding="utf-8")
    typer.echo(f"{output.name} e manifest.json atualizados.")


@app.command()
def index(
    model: Annotated[
        str | None, typer.Option(help="Modelo de embeddings (padrão: LEGISRAG_EMBEDDING_MODEL).")
    ] = None,
) -> None:
    """Cria o índice híbrido (LanceDB + BM25) a partir de data/processed/chunks.jsonl."""
    chunks_path = config.processed_dir() / "chunks.jsonl"
    if not chunks_path.exists():
        typer.echo("Trechos não encontrados: rode `make ingest` antes.", err=True)
        raise typer.Exit(code=1)
    meta = build_index(load_chunks(chunks_path), make_embedder(model), config.index_dir())
    typer.echo(f"Índice criado: {meta.trechos} trechos, embeddings {meta.embedding_model}.")


def _print_resposta(svc: RetrievalService, pergunta: str, k: int) -> None:
    resposta = svc.ask(pergunta, k)
    typer.echo(resposta.mensagem)
    if resposta.status is Status.OK:
        for c in resposta.citacoes:
            alterado = " [alterado]" if c.alterado else ""
            typer.echo(f"\n- {c.citacao}{alterado} ({c.url})\n  {c.texto[:400]}")
    typer.echo(f"\n{resposta.aviso}")


@app.command()
def ask(
    pergunta: str,
    k: Annotated[int, typer.Option(help="Quantidade de dispositivos.")] = 5,
) -> None:
    """Responde a uma pergunta citando os dispositivos legais (modo somente recuperação)."""
    _print_resposta(build_service(), pergunta, k)


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:  # pragma: no cover - sobe servidor
    """Sobe a API (FastAPI) em http://HOST:PORT (documentação em /docs)."""
    import uvicorn  # noqa: PLC0415 - só carrega o servidor quando necessário

    uvicorn.run("legisrag.app:app", host=host, port=port)
