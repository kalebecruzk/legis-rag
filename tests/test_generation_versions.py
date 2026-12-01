from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from legisrag.api import create_app
from legisrag.chunking import chunk_law
from legisrag.embeddings import HashEmbedder
from legisrag.index import build_index, check_fresh, load_index
from legisrag.llm import FakeLLM, LLMError
from legisrag.models import Chunk, Lei
from legisrag.retrieval import HybridRetriever
from legisrag.service import AVISO, FALHA_LLM, AnswerService, Modo, Status, configured_llm
from legisrag.text import flatten_html
from legisrag.versions import Op, article_history, comparar, load_leis


@pytest.fixture(scope="module")
def retriever(hash_index: Path) -> HybridRetriever:
    return HybridRetriever(load_index(hash_index), HashEmbedder(), min_similarity=0.2)


class BrokenLLM:
    name = "quebrado"

    def complete(self, system: str, user: str) -> str:
        raise LLMError("HTTP 503 do provedor de LLM")


def test_generation_with_valid_citations(retriever: HybridRetriever) -> None:
    resposta = AnswerService(retriever, llm=FakeLLM(), k=3).ask("neutralidade de rede")
    assert resposta.status is Status.OK
    assert resposta.modo is Modo.GERACAO
    assert resposta.modelo == "fake"
    assert resposta.resposta is not None and resposta.resposta.endswith("[1]")
    assert resposta.citacoes[0].citado_na_resposta
    assert not resposta.citacoes[1].citado_na_resposta
    assert resposta.aviso == AVISO
    assert resposta.diagnostico["validacao"] == "resposta sustentada pelos trechos citados"


def test_model_refusal_becomes_no_legal_basis(retriever: HybridRetriever) -> None:
    resposta = AnswerService(retriever, llm=FakeLLM(resposta="SEM_BASE_LEGAL")).ask(
        "neutralidade de rede"
    )
    assert resposta.status is Status.SEM_BASE_LEGAL
    assert resposta.citacoes == []


def test_unsupported_answer_is_discarded(retriever: HybridRetriever) -> None:
    resposta = AnswerService(retriever, llm=FakeLLM(resposta="Sim, pode.")).ask(
        "neutralidade de rede"
    )
    assert resposta.status is Status.SEM_BASE_LEGAL
    assert "descartada" in resposta.mensagem


def test_llm_failure_falls_back_to_retrieval(retriever: HybridRetriever) -> None:
    resposta = AnswerService(retriever, llm=BrokenLLM()).ask("neutralidade de rede")
    assert resposta.status is Status.OK
    assert resposta.modo is Modo.SOMENTE_RECUPERACAO
    assert resposta.mensagem == FALHA_LLM
    assert resposta.citacoes
    assert "503" in str(resposta.diagnostico["erro_llm"])


def test_out_of_scope_never_calls_llm(retriever: HybridRetriever) -> None:
    llm = FakeLLM()
    resposta = AnswerService(retriever, llm=llm).ask("alíquota icms paulo")
    assert resposta.status is Status.SEM_BASE_LEGAL
    assert llm.chamadas == []


def test_misconfigured_llm_is_reported(
    monkeypatch: pytest.MonkeyPatch, retriever: HybridRetriever
) -> None:
    monkeypatch.setenv("LEGISRAG_LLM_PROVIDER", "anthropic")
    monkeypatch.delenv("LEGISRAG_LLM_MODEL", raising=False)
    llm, aviso = configured_llm()
    assert llm is None and aviso is not None
    resposta = AnswerService(retriever, llm=llm, aviso_config=aviso).ask("neutralidade de rede")
    assert resposta.modo is Modo.SOMENTE_RECUPERACAO
    assert "LEGISRAG_LLM_MODEL" in str(resposta.diagnostico["configuracao_llm"])


# --- versões ------------------------------------------------------------------------------


def test_comparar_word_diff() -> None:
    diff = comparar("órgão da administração pública", "entidade da administração pública federal")
    assert [(d.op, d.texto) for d in diff] == [
        (Op.REMOVIDO, "órgão"),
        (Op.INCLUIDO, "entidade"),
        (Op.IGUAL, "da administração pública"),
        (Op.INCLUIDO, "federal"),
    ]


def test_article_history_lgpd_art5(real_leis: dict[str, Lei]) -> None:
    hist = article_history(real_leis["lgpd"], "5")
    assert hist.alterado
    citacoes = [d.citacao for d in hist.dispositivos]
    assert "LGPD, art. 5º, XIX" in citacoes
    xix = next(d for d in hist.dispositivos if d.citacao == "LGPD, art. 5º, XIX")
    assert len(xix.redacoes_anteriores) >= 2
    assert any(a.norma for a in xix.anotacoes)
    assert {d.op for d in xix.redacoes_anteriores[0].diff_para_atual} >= {Op.IGUAL}
    assert xix.url.startswith("https://www.planalto.gov.br/")


def test_article_without_changes(real_leis: dict[str, Lei]) -> None:
    hist = article_history(real_leis["mci"], "9")
    assert not hist.alterado
    assert hist.dispositivos == []
    assert len(article_history(real_leis["mci"], "9", somente_alterados=False).dispositivos) > 1


@pytest.mark.parametrize("law_id", ["lgpd", "mci", "cdc"])
def test_displayed_previous_wording_exists_in_collected_source(
    real_leis: dict[str, Lei], real_raw: dict[str, bytes], law_id: str
) -> None:
    """Toda redação anterior exibida (histórico da API e dos trechos) existe na fonte coletada."""
    fonte = flatten_html(real_raw[law_id])
    lei = real_leis[law_id]
    exibidos: list[str] = []
    for artigo in lei.artigos:
        for d in article_history(lei, artigo.numero).dispositivos:
            exibidos.extend(r.texto for r in d.redacoes_anteriores)
            for r in d.redacoes_anteriores:
                exibidos.extend(t.texto for t in r.diff_para_atual if t.op is not Op.INCLUIDO)
    for chunk in chunk_law(lei):
        for h in chunk.historico:
            exibidos.extend(v.texto for v in h.versoes_anteriores)
    assert exibidos
    ausentes = [t for t in exibidos for linha in t.split("\n") if linha not in fonte]
    assert ausentes == []


def test_chunks_carry_history(real_chunks: list[Chunk]) -> None:
    lgpd5 = next(c for c in real_chunks if c.id == "lgpd:art5:caput:incxix")
    assert lgpd5.alterado
    assert lgpd5.historico[0].citacao == "LGPD, art. 5º, XIX"
    assert lgpd5.historico[0].versoes_anteriores
    assert all(not c.historico for c in real_chunks if not c.alterado)


def test_load_leis(tmp_path: Path, real_leis: dict[str, Lei]) -> None:
    (tmp_path / "mci.json").write_text(real_leis["mci"].model_dump_json(), encoding="utf-8")
    assert list(load_leis(tmp_path)) == ["mci"]


# --- API -----------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def client(retriever: HybridRetriever, real_leis: dict[str, Lei]) -> Iterator[TestClient]:
    svc = AnswerService(retriever, llm=FakeLLM(), leis=real_leis)
    with TestClient(create_app(lambda: svc)) as c:
        yield c


def test_api_versions(client: TestClient) -> None:
    r = client.get("/versoes/LGPD/5")
    assert r.status_code == 200
    assert r.json()["lei"] == "LGPD"
    assert client.get("/versoes/xyz/5").status_code == 404
    assert client.get("/versoes/lgpd/999").status_code == 404


def test_api_health_reports_llm(client: TestClient) -> None:
    assert client.get("/health").json()["llm"] == "fake"


# --- índice ---------------------------------------------------------------------------------


def test_reindex_swaps_atomically(
    tmp_path: Path, real_chunks: list[Chunk], monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "index"
    build_index(real_chunks[:5], HashEmbedder(), out)
    build_index(real_chunks[:7], HashEmbedder(), out)
    assert load_index(out).meta.trechos == 7
    assert sorted(p.name for p in tmp_path.iterdir()) == ["index"]

    class Boom(HashEmbedder):
        def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
            raise RuntimeError("falhou no meio")

    with pytest.raises(RuntimeError):
        build_index(real_chunks[:3], Boom(), out)
    assert load_index(out).meta.trechos == 7

    def fail_rename(self: Path, target: Path) -> Path:
        if self.name.startswith(".index-") and not self.name.endswith("-old"):
            raise OSError("disco cheio")
        return original_rename(self, target)

    original_rename = Path.rename
    monkeypatch.setattr(Path, "rename", fail_rename)
    with pytest.raises(OSError):
        build_index(real_chunks[:3], HashEmbedder(), out)
    monkeypatch.undo()
    assert load_index(out).meta.trechos == 7
    assert sorted(p.name for p in tmp_path.iterdir()) == ["index"]


def test_check_fresh(tmp_path: Path, real_chunks: list[Chunk]) -> None:
    out = tmp_path / "index"
    build_index(real_chunks[:3], HashEmbedder(), out)
    chunks_path = tmp_path / "chunks.jsonl"
    chunks_path.write_text("\n".join(c.model_dump_json() for c in real_chunks[:3]))
    check_fresh(load_index(out), chunks_path)
    chunks_path.write_text("\n".join(c.model_dump_json() for c in real_chunks[:4]))
    with pytest.raises(RuntimeError, match="make ingest index"):
        check_fresh(load_index(out), chunks_path)
