"""Testes sobre os textos oficiais versionados em data/raw (sem rede)."""

from __future__ import annotations

import pytest

from legisrag.chunking import chunk_law
from legisrag.models import Lei, Situacao
from legisrag.verify import verify_law

BASE_ARTICLES = {"lgpd": 65, "mci": 32, "cdc": 119}
# Vetos presidenciais conhecidos, conferidos no texto do Planalto.
VETADOS = {
    "lgpd": {"28", "55", "56", "57", "58", "59"},
    "cdc": {"11", "15", "16", "45", "62", "85", "86", "89", "96", "108", "109"},
}


@pytest.mark.parametrize("law_id", ["lgpd", "mci", "cdc"])
def test_all_base_articles_present(real_leis: dict[str, Lei], law_id: str) -> None:
    numeros = {a.numero for a in real_leis[law_id].artigos}
    assert {str(n) for n in range(1, BASE_ARTICLES[law_id] + 1)} <= numeros
    assert len(numeros) == len(real_leis[law_id].artigos), "artigo duplicado"


@pytest.mark.parametrize("law_id", ["lgpd", "cdc"])
def test_vetoed_articles(real_leis: dict[str, Lei], law_id: str) -> None:
    vetados = {a.numero for a in real_leis[law_id].artigos if a.situacao is Situacao.VETADO}
    assert VETADOS[law_id] <= vetados


@pytest.mark.parametrize("law_id", ["lgpd", "mci", "cdc"])
def test_every_displayed_text_exists_in_source(
    real_leis: dict[str, Lei], real_raw: dict[str, bytes], law_id: str
) -> None:
    """Texto vigente e redações anteriores vêm literalmente da página coletada do Planalto."""
    problemas = verify_law(real_leis[law_id], real_raw[law_id])
    assert problemas == [], "\n".join(map(str, problemas[:10]))


def test_lgpd_article_7_structure(real_leis: dict[str, Lei]) -> None:
    art7 = real_leis["lgpd"].artigo("7")
    assert art7.caput.texto.startswith("Art. 7º O tratamento de dados pessoais somente poderá")
    assert len(art7.caput.filhos) == 10
    assert (
        art7.caput.filhos[0].texto == "I - mediante o fornecimento de consentimento pelo titular;"
    )
    assert "Seção I Dos Requisitos para o Tratamento de Dados Pessoais" in art7.estrutura


def test_lgpd_definitions_have_previous_versions(real_leis: dict[str, Lei]) -> None:
    art5 = real_leis["lgpd"].artigo("5")
    xix = next(i for i in art5.caput.filhos if i.rotulo == "XIX")
    assert xix.texto.startswith("XIX - autoridade nacional:")
    assert len(xix.versoes_anteriores) >= 2
    assert xix.alterado


def test_mci_article_19_paragraphs(real_leis: dict[str, Lei]) -> None:
    art19 = real_leis["mci"].artigo("19")
    assert [p.rotulo for p in art19.paragrafos] == ["§ 1º", "§ 2º", "§ 3º", "§ 4º"]
    assert art19.ancora == "art19"


def test_cdc_article_6_was_amended(real_leis: dict[str, Lei]) -> None:
    art6 = real_leis["cdc"].artigo("6")
    iii = art6.caput.filhos[2]
    assert iii.rotulo == "III"
    assert "tributos incidentes" in iii.texto
    assert "tributos incidentes" not in iii.versoes_anteriores[0].texto


@pytest.mark.parametrize("law_id", ["lgpd", "mci", "cdc"])
def test_chunks_are_citable(real_leis: dict[str, Lei], law_id: str) -> None:
    chunks = chunk_law(real_leis[law_id])
    assert chunks
    assert len({c.id for c in chunks}) == len(chunks)
    for chunk in chunks:
        assert chunk.citacao.startswith(real_leis[law_id].sigla + ", art. ")
        assert chunk.url.startswith("https://www.planalto.gov.br/")
        assert chunk.texto.strip()
        assert len(chunk.texto) <= 2500


def test_cdc_article_57_caput_and_paragraphs(real_leis: dict[str, Lei]) -> None:
    art57 = real_leis["cdc"].artigo("57")
    assert art57.situacao is Situacao.VIGENTE
    assert art57.caput.texto.startswith("Art. 57. A pena de multa")
    vigentes = [p.rotulo for p in art57.paragrafos if p.situacao is Situacao.VIGENTE]
    assert vigentes == ["§ 1º", "§ 2º"]
    assert not real_leis["cdc"].artigo("56").paragrafos[1:]
    normas = [n.norma for n in real_leis["cdc"].normas_alteradoras]
    assert "Lei nº 8.703, de 1993" in normas


def test_amending_articles_do_not_import_other_laws_units(real_leis: dict[str, Lei]) -> None:
    assert real_leis["cdc"].artigo("113").paragrafos == []
    assert real_leis["lgpd"].artigo("60").caput.filhos == []


def test_mci_struck_heading_and_history(real_leis: dict[str, Lei]) -> None:
    mci = real_leis["mci"]
    assert mci.artigo("7").estrutura == ["CAPÍTULO II DOS DIREITOS E GARANTIAS DOS USUÁRIOS"]
    iii = next(i for i in mci.artigo("12").caput.filhos if i.rotulo == "III")
    assert iii.versoes_anteriores
    assert all("Rejeitada" not in p.texto for p in mci.artigo("11").paragrafos)


def test_lgpd_source_typo_is_reported(real_leis: dict[str, Lei]) -> None:
    lgpd = real_leis["lgpd"]
    assert any("15.452" in i and "15.352" in i for i in lgpd.inconsistencias_fonte)
    assert lgpd.normas_alteradoras[-1].norma == "Lei nº 15.352, de 2026"
