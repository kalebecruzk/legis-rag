from __future__ import annotations

from legisrag.models import Lei, VersaoAnterior
from legisrag.verify import verify_law


def test_fixture_matches_source(mini_lei: Lei, mini_raw: bytes) -> None:
    assert verify_law(mini_lei, mini_raw) == []


def test_invented_previous_version_is_detected(mini_lei: Lei, mini_raw: bytes) -> None:
    lei = mini_lei.model_copy(deep=True)
    inciso = lei.artigo("2").caput.filhos[1]
    inciso.versoes_anteriores.append(VersaoAnterior(texto="II - redação inventada;"))
    problemas = verify_law(lei, mini_raw)
    assert len(problemas) == 1
    assert "redação anterior 2" in str(problemas[0])


def test_altered_current_text_is_detected(mini_lei: Lei, mini_raw: bytes) -> None:
    lei = mini_lei.model_copy(deep=True)
    lei.artigo("1").caput.texto += " Frase que não existe na lei."
    assert len(verify_law(lei, mini_raw)) == 1
