from __future__ import annotations

import pytest

from legisrag.annotations import classify, parse_norma, split_annotations
from legisrag.models import TipoAnotacao


@pytest.mark.parametrize(
    ("inner", "tipo"),
    [
        ("Redação dada pela Lei nº 13.853, de 2019", TipoAnotacao.REDACAO_DADA),
        ("Incluído pela Medida Provisória nº 869, de 2018", TipoAnotacao.INCLUIDO),
        ("Revogado pela Lei nº 14.010, de 2020", TipoAnotacao.REVOGADO),
        ("Renumerado do parágrafo único pela Lei nº 13.486, de 2017", TipoAnotacao.RENUMERADO),
        ("Vide Lei nº 13.425, de 2017", TipoAnotacao.VIDE),
        ("Vigência", TipoAnotacao.VIGENCIA),
        ("Rejeitada", TipoAnotacao.OUTRO),
        ("VETADO", None),
        ("art. 5º", None),
    ],
)
def test_classify(inner: str, tipo: TipoAnotacao | None) -> None:
    assert classify(inner) is tipo


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Redação dada pela Lei nº 9.008, de 21.3.1995", ("Lei nº 9.008, de 1995", 1995)),
        (
            "Incluído pela Lei Complementar nº 182, de 2021",
            ("Lei Complementar nº 182, de 2021", 2021),
        ),
        (
            "Redação dada pela Medida Provisória nº 1.317, de 2025",
            ("Medida Provisória nº 1.317, de 2025", 2025),
        ),
        ("Incluído pela Lei n.º 8.656, de 21.5.93", ("Lei nº 8.656, de 1993", 1993)),
        ("Vigência", (None, None)),
    ],
)
def test_parse_norma(texto: str, esperado: tuple[str | None, int | None]) -> None:
    assert parse_norma(texto) == esperado


def test_split_multiple_trailing_notes() -> None:
    body, notes = split_annotations(
        "III - texto; (Redação dada pela Lei nº 12.741, de 2012) Vigência (Vide Lei nº 1, de 2000)."
    )
    assert body == "III - texto;"
    assert [n.tipo for n in notes] == [TipoAnotacao.REDACAO_DADA, TipoAnotacao.VIDE]


def test_body_parentheses_are_kept() -> None:
    body, notes = split_annotations("Art. 3º (VETADO).")
    assert body == "Art. 3º (VETADO)."
    assert notes == []
    body, notes = split_annotations("I - o que diz o inciso (ver art. 5º)")
    assert body.endswith("(ver art. 5º)")
    assert notes == []


def test_note_that_is_the_whole_content_stays_in_body() -> None:
    body, notes = split_annotations("§ 3º (Revogado pela Lei nº 9.999, de 2021).")
    assert body == "§ 3º (Revogado pela Lei nº 9.999, de 2021)."
    assert notes == []


def test_unbalanced_parenthesis_stops() -> None:
    assert split_annotations("texto com ) solto)") == ("texto com ) solto)", [])
