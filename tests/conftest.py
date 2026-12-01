from __future__ import annotations

from pathlib import Path

import pytest

from legisrag.models import Lei
from legisrag.parse import parse_law
from legisrag.sources import LAWS, LawSource

FIXTURES = Path(__file__).parent / "fixtures"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"

MINI = LawSource(
    id="mini",
    sigla="MINI",
    nome="Lei de Teste",
    titulo_oficial="Lei nº 1.234, de 1º de janeiro de 2020",
    url="https://www.planalto.gov.br/ccivil_03/teste/l1234.htm",
)


@pytest.fixture(scope="session")
def mini_raw() -> bytes:
    return (FIXTURES / "mini_lei.html").read_bytes()


@pytest.fixture(scope="session")
def mini_lei(mini_raw: bytes) -> Lei:
    return parse_law(MINI, mini_raw)


@pytest.fixture(scope="session")
def real_raw() -> dict[str, bytes]:
    return {law.id: (RAW_DIR / law.raw_filename).read_bytes() for law in LAWS}


@pytest.fixture(scope="session")
def real_leis(real_raw: dict[str, bytes]) -> dict[str, Lei]:
    return {law.id: parse_law(law, real_raw[law.id]) for law in LAWS}
