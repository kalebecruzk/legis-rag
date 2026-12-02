"""Linha de comando do LegisRAG (``legisrag --help``)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Annotated

import typer

from legisrag import config
from legisrag.collect import collect as collect_sources
from legisrag.collect import load_manifest, write_manifest
from legisrag.datasources import render, sync_manifest
from legisrag.embeddings import make_embedder
from legisrag.evaluation import (
    compare,
    evaluate,
    load_baseline,
    load_config,
    load_gold,
    make_judge,
    render_markdown,
    write_baseline,
)
from legisrag.index import IndexMeta, build_index, corpus_hash, load_chunks
from legisrag.ingest import ingest as run_ingest
from legisrag.ingest import parse_all
from legisrag.service import AnswerService, Status, build_service
from legisrag.versions import article_history, load_leis

app = typer.Typer(
    help="LegisRAG: legislação brasileira com citação do artigo exato.", no_args_is_help=True
)

DATA_SOURCES = config.PROJECT_ROOT / "DATA_SOURCES.md"
EVAL_DIR = config.PROJECT_ROOT / "eval"


@app.callback()
def _startup() -> None:
    config.load_dotenv()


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
    se_preciso: Annotated[
        bool,
        typer.Option(
            "--se-preciso",
            help="Roda a ingestão e só recria o índice se ele faltar ou estiver desatualizado.",
        ),
    ] = False,
) -> None:
    """Cria o índice híbrido (LanceDB + BM25) a partir de data/processed/chunks.jsonl."""
    chunks_path = config.processed_dir() / "chunks.jsonl"
    if se_preciso:
        ingest()
        meta_path = config.index_dir() / "meta.json"
        if meta_path.exists():
            meta_atual = IndexMeta.model_validate_json(meta_path.read_text(encoding="utf-8"))
            if meta_atual.corpus_sha256 == corpus_hash(load_chunks(chunks_path)):
                typer.echo(f"Índice atualizado em {config.index_dir()}.")
                return
    if not chunks_path.exists():
        typer.echo("Trechos não encontrados: rode `make ingest` antes.", err=True)
        raise typer.Exit(code=1)
    meta = build_index(load_chunks(chunks_path), make_embedder(model), config.index_dir())
    typer.echo(f"Índice criado: {meta.trechos} trechos, embeddings {meta.embedding_model}.")


def _print_resposta(svc: AnswerService, pergunta: str, k: int) -> None:
    resposta = svc.ask(pergunta, k)
    typer.echo(resposta.mensagem)
    if resposta.resposta:
        typer.echo(f"\n{resposta.resposta}")
    if resposta.status is Status.OK:
        for c in resposta.citacoes:
            alterado = " [alterado]" if c.alterado else ""
            typer.echo(f"\n[{c.numero}] {c.citacao}{alterado} ({c.url})\n  {c.texto}")
    typer.echo(f"\n{resposta.aviso}")


@app.command()
def ask(
    pergunta: str,
    k: Annotated[int, typer.Option(help="Quantidade de dispositivos.")] = 5,
) -> None:
    """Responde a uma pergunta citando os dispositivos legais (modo somente recuperação)."""
    _print_resposta(build_service(), pergunta, k)


@app.command()
def versoes(
    lei: Annotated[str, typer.Argument(help="lgpd, mci ou cdc")],
    artigo: Annotated[str, typer.Argument(help="Número do artigo, ex.: 5 ou 55-A")],
) -> None:
    """Mostra o que foi alterado no artigo, com a redação anterior riscada no Planalto."""
    leis = load_leis(config.processed_dir())
    if lei.lower() not in leis:
        typer.echo("Lei não encontrada: rode `make ingest` e use lgpd, mci ou cdc.", err=True)
        raise typer.Exit(code=1)
    try:
        hist = article_history(leis[lei.lower()], artigo)
    except KeyError as exc:
        typer.echo(str(exc).strip("'\""), err=True)
        raise typer.Exit(code=1) from exc
    if not hist.dispositivos:
        typer.echo(f"{hist.lei}, {hist.artigo}: sem alterações registradas pelo Planalto.")
        return
    typer.echo(f"{hist.lei}, {hist.artigo}: {len(hist.dispositivos)} dispositivo(s) alterado(s)")
    for d in hist.dispositivos:
        notas = "; ".join(a.texto for a in d.anotacoes) or "sem nota"
        typer.echo(f"\n- {d.citacao} [{d.situacao.value}] ({notas})")
        if d.texto_atual:
            typer.echo(f"  Atual: {d.texto_atual}")
        for i, r in enumerate(d.redacoes_anteriores, start=1):
            typer.echo(f"  Anterior {i}: {r.texto}")
    typer.echo(f"\n{hist.fonte}")


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:  # pragma: no cover - sobe servidor
    """Sobe a API (FastAPI) em http://HOST:PORT (documentação em /docs)."""
    import uvicorn  # noqa: PLC0415 - só carrega o servidor quando necessário

    uvicorn.run("legisrag.app:app", host=host, port=port)


@app.command(name="eval")
def eval_(
    ouro: Annotated[Path, typer.Option(help="Conjunto de ouro (JSONL).")] = EVAL_DIR / "ouro.jsonl",
    saida: Annotated[Path, typer.Option(help="Pasta do relatório.")] = EVAL_DIR / "relatorios",
    baseline: Annotated[Path, typer.Option(help="Métricas de referência.")] = EVAL_DIR
    / "baseline.json",
    atualizar_baseline: Annotated[
        bool, typer.Option(help="Grava as métricas atuais como nova referência.")
    ] = False,
    juiz: Annotated[
        bool, typer.Option(help="Mede fidelidade com LLM-juiz (exige chave; uso manual).")
    ] = False,
) -> None:
    """Avalia recuperação, recusa e (com LLM) geração; falha se as métricas caírem."""
    cfg = load_config(EVAL_DIR / "config.toml")
    svc = build_service()
    llm_juiz = make_judge(dict(os.environ)) if juiz else None
    if juiz and llm_juiz is None:
        typer.echo("--juiz exige LEGISRAG_JUIZ_PROVIDER ou LEGISRAG_LLM_PROVIDER.", err=True)
        raise typer.Exit(code=2)
    configuracao = {
        "modelo_embeddings": svc.retriever.embedder.name,
        "llm": svc.llm.name if svc.llm else "nenhum (somente recuperação)",
        "juiz": llm_juiz.name if llm_juiz else "nenhum",
        "min_similaridade": str(svc.retriever.min_similarity),
        "min_bm25": str(svc.retriever.min_bm25),
    }
    rel = evaluate(svc, load_gold(ouro), configuracao, llm_juiz)
    comparacao = compare(rel.metricas, load_baseline(baseline), cfg)
    saida.mkdir(parents=True, exist_ok=True)
    (saida / "ultimo.md").write_text(render_markdown(rel, comparacao, cfg), encoding="utf-8")
    (saida / "ultimo.json").write_text(rel.model_dump_json(indent=2), encoding="utf-8")
    for c in comparacao:
        typer.echo(f"{c.metrica}: {c.atual:.3f}" + (" (REGREDIU)" if c.regrediu else ""))
    typer.echo(f"Relatório: {saida / 'ultimo.md'}")
    if atualizar_baseline:
        write_baseline(rel, baseline)
        typer.echo(f"Referência atualizada: {baseline}")
    elif any(c.regrediu for c in comparacao):
        raise typer.Exit(code=1)
