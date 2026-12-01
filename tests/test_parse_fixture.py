from __future__ import annotations

import pytest

from legisrag.models import Lei, Situacao, TipoAnotacao, TipoDispositivo
from legisrag.parse import article_label, classify_block, ordinal


def test_ordinal_labels() -> None:
    assert ordinal(1) == "1º"
    assert ordinal(9) == "9º"
    assert ordinal(10) == "10"
    assert article_label("55", "A") == ("55-A", "Art. 55-A")
    assert article_label("5 7", None) == ("57", "Art. 57")


def test_classify_block() -> None:
    art = classify_block("Art. 10. Esta Lei")
    assert art is not None and art.tipo is None and art.numero == "10"
    par = classify_block("Parágrafo único. Texto")
    assert par is not None and par.rotulo == "Parágrafo único"
    inc = classify_block("XIX - autoridade nacional")
    assert inc is not None and inc.tipo is TipoDispositivo.INCISO and inc.rotulo == "XIX"
    ali = classify_block("b) as normas")
    assert ali is not None and ali.tipo is TipoDispositivo.ALINEA
    item = classify_block("2. segundo item")
    assert item is not None and item.tipo is TipoDispositivo.ITEM
    assert classify_block("Pena - Detenção") is None
    assert classify_block("Isto não é dispositivo") is None


def test_articles_and_end_of_law(mini_lei: Lei) -> None:
    assert [a.numero for a in mini_lei.artigos] == ["1", "2", "3", "4", "4-A", "10"]


def test_headings(mini_lei: Lei) -> None:
    assert mini_lei.artigo("1").estrutura == ["CAPÍTULO I DISPOSIÇÕES GERAIS"]
    assert mini_lei.artigo("3").estrutura == [
        "CAPÍTULO I DISPOSIÇÕES GERAIS",
        "Seção I - Das Penalidades",
    ]


def test_annotations_are_split_from_body(mini_lei: Lei) -> None:
    par = mini_lei.artigo("1").paragrafos[0]
    assert par.texto == "Parágrafo único. Aplica-se também a dados fictícios."
    assert [a.tipo for a in par.anotacoes] == [TipoAnotacao.INCLUIDO]
    note = par.anotacoes[0]
    assert note.norma == "Lei nº 9.999, de 2021"
    assert note.ano == 2021
    assert note.href == "https://www.planalto.gov.br/ccivil_03/teste/L9999.htm#art2"
    assert par.ancora == "art1p"


def test_hierarchy_and_previous_version(mini_lei: Lei) -> None:
    art2 = mini_lei.artigo("2")
    incisos = art2.caput.filhos
    assert [i.rotulo for i in incisos] == ["I", "II", "III"]
    assert incisos[1].texto == "II - a finalidade específica;"
    assert [v.texto for v in incisos[1].versoes_anteriores] == ["II - a finalidade antiga;"]
    assert incisos[1].alterado
    assert [a.rotulo for a in incisos[2].filhos] == ["a", "b"]
    assert art2.alterado


def test_struck_only_paragraph_is_historical(mini_lei: Lei) -> None:
    par = mini_lei.artigo("2").paragrafos[0]
    assert par.rotulo == "§ 1º"
    assert par.situacao is Situacao.HISTORICO
    assert par.texto == ""
    versao = par.versoes_anteriores[0]
    assert versao.texto == "§ 1º Texto revogado sem substituto."
    assert versao.anotacoes[0].norma == "Medida Provisória nº 100, de 2019"


def test_vetoed_and_revoked(mini_lei: Lei) -> None:
    assert mini_lei.artigo("3").situacao is Situacao.VETADO
    art4 = mini_lei.artigo("4")
    assert (
        art4.caput.texto == "Art. 4º Constitui crime fictício:\nPena - Detenção de um a dois anos."
    )
    par1, par2 = art4.paragrafos
    assert par1.texto == "§ 1º Se culposo, a pena é reduzida."
    assert par2.situacao is Situacao.REVOGADO
    assert any(a.tipo is TipoAnotacao.REVOGADO for a in par2.anotacoes)


def test_article_only_in_struck_text(mini_lei: Lei) -> None:
    art = mini_lei.artigo("4-A")
    assert art.rotulo == "Art. 4º-A"
    assert art.situacao is Situacao.HISTORICO
    assert art.caput.versoes_anteriores[0].texto == (
        "Art. 4º-A Artigo criado por medida provisória não convertida."
    )
    inciso = art.caput.filhos[0]
    assert inciso.situacao is Situacao.HISTORICO
    assert inciso.versoes_anteriores[0].texto == "I - inciso da MP;\nContinuação riscada."


def test_altering_norms_and_version(mini_lei: Lei) -> None:
    assert [n.norma for n in mini_lei.normas_alteradoras] == [
        "Medida Provisória nº 100, de 2019",
        "Lei nº 9.999, de 2021",
    ]
    assert mini_lei.versao.endswith("Lei nº 9.999, de 2021")


def test_missing_article_raises(mini_lei: Lei) -> None:
    with pytest.raises(KeyError):
        mini_lei.artigo("999")
