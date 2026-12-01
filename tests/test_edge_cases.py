"""Casos de HTML irregular encontrados no Planalto (revisão do PR #1)."""

from __future__ import annotations

from pathlib import Path

import pytest

from legisrag.annotations import is_annotation_only, norma_from_href
from legisrag.html_blocks import extract_blocks
from legisrag.models import Lei, Situacao, TipoAnotacao
from legisrag.parse import parse_law
from legisrag.sources import LawSource
from legisrag.verify import verify_law

EDGE = LawSource(
    id="edge",
    sigla="EDGE",
    nome="Lei de Casos Limite",
    titulo_oficial="Lei nº 5.555, de 2020",
    url="https://www.planalto.gov.br/ccivil_03/teste/l5555.htm",
)
RAW = (Path(__file__).parent / "fixtures" / "edge_cases.html").read_bytes()


@pytest.fixture(scope="module")
def lei() -> Lei:
    return parse_law(EDGE, RAW)


def test_misnested_tags_keep_the_article(lei: Lei) -> None:
    art1 = lei.artigo("1")
    assert art1.situacao is Situacao.VIGENTE
    assert art1.caput.texto == "Art. 1º Regra vigente, com HTML fora de ordem."
    assert [p.rotulo for p in art1.paragrafos if p.situacao is Situacao.VIGENTE] == [
        "§ 1º",
        "§ 2º",
    ]


def test_br_splits_distinct_struck_units(lei: Lei) -> None:
    art1 = lei.artigo("1")
    assert [v.texto for v in art1.caput.versoes_anteriores] == ["Art. 1º Regra antiga."]
    unico = next(p for p in art1.paragrafos if p.rotulo == "Parágrafo único")
    assert unico.situacao is Situacao.HISTORICO
    assert unico.versoes_anteriores[0].texto == "Parágrafo único. Parágrafo antigo."
    assert unico.versoes_anteriores[0].ancora == "art1p"
    nota = unico.versoes_anteriores[0].anotacoes[0]
    assert nota.tipo is TipoAnotacao.INCLUIDO
    assert nota.norma == "Lei nº 2.222, de 1993"


def test_struck_text_with_plain_notes_is_history(lei: Lei) -> None:
    par2 = lei.artigo("1").paragrafos[1]
    assert par2.texto == "§ 2º Curto."
    assert [v.texto for v in par2.versoes_anteriores] == ["§ 2º Curto."]
    tipos = [a.tipo for a in par2.versoes_anteriores[0].anotacoes]
    assert tipos == [TipoAnotacao.REVOGADO, TipoAnotacao.OUTRO]
    assert lei.artigo("1").paragrafos[0].texto == "§ 1º Parágrafo vigente."


def test_struck_heading_does_not_change_hierarchy(lei: Lei) -> None:
    assert lei.artigo("1").estrutura == ["CAPÍTULO I DAS REGRAS"]


def test_quoted_text_from_other_law_is_not_a_unit(lei: Lei) -> None:
    art2 = lei.artigo("2")
    assert art2.paragrafos == []
    assert art2.caput.texto.splitlines()[1:] == [
        '"§ 4º Parágrafo de outra lei.',
        '§ 5º Outro parágrafo de outra lei."',
    ]


def test_source_typo_in_note_is_reported(lei: Lei) -> None:
    nota = lei.artigo("3").caput.anotacoes[0]
    assert nota.norma == "Lei nº 15.452, de 2026"
    assert nota.norma_link == "Lei nº 15.352, de 2026"
    assert lei.normas_alteradoras[-1].norma == "Lei nº 15.352, de 2026"
    assert len(lei.inconsistencias_fonte) == 1
    assert "15.452" in lei.inconsistencias_fonte[0]


def test_edge_fixture_matches_source(lei: Lei) -> None:
    assert verify_law(lei, RAW) == []


def test_blocks_flag_quotes_and_centering() -> None:
    blocks = extract_blocks(RAW, EDGE.url)
    assert any(b.quoted for b in blocks)
    assert blocks[1].centered
    assert all(not b.text.startswith("L5555") for b in blocks)


@pytest.mark.parametrize(
    ("href", "esperado"),
    [
        ("https://x/Lei/L15352.htm#art1", ("Lei", "15.352")),
        ("../Mpv/mpv869.htm", ("Medida Provisória", "869")),
        ("../lcp/Lcp182.htm", ("Lei Complementar", "182")),
        ("../Del/Del2848compilado.htm", ("Decreto-Lei", "2.848")),
        ("../adc-58.htm", None),
        (None, None),
    ],
)
def test_norma_from_href(href: str | None, esperado: tuple[str, str] | None) -> None:
    assert norma_from_href(href) == esperado


def test_is_annotation_only() -> None:
    assert is_annotation_only("(Revogado pela Lei nº 1, de 2000) (Rejeitada)")
    assert is_annotation_only("(Incluído pela Lei nº 1, de 2000) Vigência")
    assert not is_annotation_only("I - texto (Revogado)")
    assert not is_annotation_only("")
