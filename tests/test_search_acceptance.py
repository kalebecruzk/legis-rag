"""Critérios de aceite do marco 2 com o modelo real (job "Busca" do CI; exige rede na 1ª vez)."""

from __future__ import annotations

from pathlib import Path

import pytest

from legisrag.embeddings import make_embedder
from legisrag.index import build_index, load_index
from legisrag.models import Chunk
from legisrag.retrieval import HybridRetriever
from legisrag.service import RetrievalService, Status

pytestmark = pytest.mark.network

EM_ESCOPO = [
    ("O que é dado pessoal sensível?", "lgpd:art5:"),
    ("Qual o prazo para o consumidor reclamar de vício aparente em produto durável?", "cdc:art26:"),
    ("Por quanto tempo o provedor de conexão deve guardar os registros?", "mci:art13:"),
    ("Posso desistir de uma compra feita pela internet?", "cdc:art49:"),
    ("O provedor é responsável por conteúdo postado por terceiros?", "mci:art19:"),
    ("Quais sanções a ANPD pode aplicar?", "lgpd:art52:"),
    ("O que é publicidade enganosa?", "cdc:art37:"),
    ("O que é neutralidade de rede?", "mci:art9:"),
    ("Quando o controlador deve comunicar um incidente de segurança?", "lgpd:art48:"),
    ("Quais cláusulas contratuais são nulas de pleno direito?", "cdc:art51:"),
]
FORA_DO_ESCOPO = [
    "Qual a capital da França?",
    "Como faço para declarar o imposto de renda?",
    "Quantos dias de férias o trabalhador CLT tem por ano?",
    "Qual a receita de bolo de cenoura?",
    "Quais os requisitos para usucapião?",
]


@pytest.fixture(scope="module")
def service(tmp_path_factory: pytest.TempPathFactory, real_chunks: list[Chunk]) -> RetrievalService:
    out: Path = tmp_path_factory.mktemp("real-index")
    embedder = make_embedder()
    build_index(real_chunks, embedder, out)
    return RetrievalService(HybridRetriever(load_index(out), embedder))


@pytest.mark.parametrize(("pergunta", "esperado"), EM_ESCOPO)
def test_expected_article_in_top5(service: RetrievalService, pergunta: str, esperado: str) -> None:
    resposta = service.ask(pergunta, k=5)
    assert resposta.status is Status.OK, resposta.diagnostico
    ids = [f"{c.lei.lower()}:art{c.artigo}:" for c in resposta.citacoes]
    assert esperado in ids


@pytest.mark.parametrize("pergunta", FORA_DO_ESCOPO)
def test_out_of_scope_is_refused(service: RetrievalService, pergunta: str) -> None:
    resposta = service.ask(pergunta)
    assert resposta.status is Status.SEM_BASE_LEGAL, resposta.diagnostico
    assert resposta.citacoes == []
