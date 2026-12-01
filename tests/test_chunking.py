from __future__ import annotations

from legisrag.chunking import chunk_law
from legisrag.models import Lei, Situacao


def test_chunks_follow_structure(mini_lei: Lei) -> None:
    chunks = chunk_law(mini_lei)
    ids = [c.id for c in chunks]
    assert ids == [
        "mini:art1:caput",
        "mini:art1:parunico",
        "mini:art2:caput",
        "mini:art4:caput",
        "mini:art4:par1",
        "mini:art10:caput",
    ]
    assert all(c.situacao is Situacao.VIGENTE for c in chunks)


def test_caput_carries_its_incisos(mini_lei: Lei) -> None:
    caput = next(c for c in chunk_law(mini_lei) if c.id == "mini:art2:caput")
    assert caput.texto.splitlines() == [
        "Art. 2º São princípios:",
        "I - a transparência;",
        "II - a finalidade específica;",
        "III - a segurança, observadas:",
        "a) as boas práticas;",
        "b) as normas técnicas.",
    ]
    assert caput.alterado
    assert caput.citacao == "MINI, art. 2º, caput"
    assert caput.url.endswith("#art2")
    assert "CAPÍTULO I DISPOSIÇÕES GERAIS" in caput.contexto


def test_paragraph_context_and_citation(mini_lei: Lei) -> None:
    par = next(c for c in chunk_law(mini_lei) if c.id == "mini:art1:parunico")
    assert par.citacao == "MINI, art. 1º, parágrafo único"
    assert "Caput: Art. 1º Esta Lei" in par.contexto
    assert par.url.endswith("#art1p")


def test_large_units_split_by_structure(mini_lei: Lei) -> None:
    chunks = chunk_law(mini_lei, max_chars=60)
    by_id = {c.id: c for c in chunks}
    assert by_id["mini:art2:caput"].texto == "Art. 2º São princípios:"
    inciso = by_id["mini:art2:caput:incii"]
    assert inciso.citacao == "MINI, art. 2º, II"
    assert inciso.alterado
    assert "Art. 2º São princípios:" in inciso.contexto
    assert inciso.url.endswith("#art2ii.")
    assert by_id["mini:art2:caput:inciii"].texto == "III - a segurança, observadas:"
    assert by_id["mini:art2:caput:inciii:alia"].citacao == "MINI, art. 2º, III, a"


def test_url_falls_back_to_law(mini_lei: Lei) -> None:
    lei = mini_lei.model_copy(deep=True)
    art = lei.artigo("10")
    art.ancora = None
    art.caput.ancora = None
    chunk = next(c for c in chunk_law(lei) if c.id == "mini:art10:caput")
    assert chunk.url == lei.url
