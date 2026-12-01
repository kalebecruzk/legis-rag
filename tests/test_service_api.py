from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from legisrag.api import create_app
from legisrag.embeddings import HashEmbedder
from legisrag.index import load_index
from legisrag.retrieval import HybridRetriever
from legisrag.service import AVISO, SEM_BASE, Modo, RetrievalService, Status


@pytest.fixture(scope="module")
def service(hash_index: Path) -> RetrievalService:
    retriever = HybridRetriever(load_index(hash_index), HashEmbedder(), min_similarity=0.2)
    return RetrievalService(retriever, k=3)


def test_ask_returns_citations_with_disclaimer(service: RetrievalService) -> None:
    resposta = service.ask("neutralidade de rede")
    assert resposta.status is Status.OK
    assert resposta.modo is Modo.SOMENTE_RECUPERACAO
    assert resposta.aviso == AVISO == "Informação educativa, não é parecer jurídico."
    assert len(resposta.citacoes) == 3
    c = resposta.citacoes[0]
    assert c.citacao.startswith(f"{c.lei}, art. ")
    assert c.url.startswith("https://www.planalto.gov.br/")
    assert c.texto
    assert "melhor_similaridade" in resposta.diagnostico


def test_ask_refuses_out_of_scope(service: RetrievalService) -> None:
    resposta = service.ask("alíquota icms paulo")
    assert resposta.status is Status.SEM_BASE_LEGAL
    assert resposta.mensagem == SEM_BASE
    assert resposta.citacoes == []
    assert resposta.aviso == AVISO


@pytest.fixture(scope="module")
def client(service: RetrievalService) -> Iterator[TestClient]:
    with TestClient(create_app(lambda: service)) as c:
        yield c


def test_health(client: TestClient) -> None:
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["embedding"] == "hash-256"
    assert body["trechos"] > 500


def test_search_endpoint(client: TestClient) -> None:
    r = client.get("/search", params={"q": "neutralidade de rede", "k": 2})
    assert r.status_code == 200
    body = r.json()
    assert len(body["resultados"]) == 2
    assert body["aviso"] == AVISO


def test_ask_endpoint(client: TestClient) -> None:
    r = client.post("/ask", json={"pergunta": "neutralidade de rede", "k": 2})
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    r = client.post("/ask", json={"pergunta": "alíquota icms paulo"})
    assert r.json()["status"] == "sem_base_legal"
    assert r.json()["aviso"] == AVISO


@pytest.mark.parametrize(
    "payload", [{"pergunta": "oi"}, {"pergunta": "x" * 501}, {"pergunta": "válida", "k": 0}]
)
def test_ask_validation(client: TestClient, payload: dict[str, object]) -> None:
    assert client.post("/ask", json=payload).status_code == 422
