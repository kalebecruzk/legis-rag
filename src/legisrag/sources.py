"""Registro das leis do corpus. URLs verificadas no portal do Planalto."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LawSource:
    id: str
    sigla: str
    nome: str
    titulo_oficial: str
    url: str

    @property
    def raw_filename(self) -> str:
        return f"{self.id}.html"


LAWS: tuple[LawSource, ...] = (
    LawSource(
        id="lgpd",
        sigla="LGPD",
        nome="Lei Geral de Proteção de Dados Pessoais",
        titulo_oficial="Lei nº 13.709, de 14 de agosto de 2018",
        url="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm",
    ),
    LawSource(
        id="mci",
        sigla="MCI",
        nome="Marco Civil da Internet",
        titulo_oficial="Lei nº 12.965, de 23 de abril de 2014",
        url="https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2014/lei/l12965.htm",
    ),
    LawSource(
        id="cdc",
        sigla="CDC",
        nome="Código de Defesa do Consumidor",
        titulo_oficial="Lei nº 8.078, de 11 de setembro de 1990",
        url="https://www.planalto.gov.br/ccivil_03/leis/l8078.htm",
    ),
)

LAWS_BY_ID: dict[str, LawSource] = {law.id: law for law in LAWS}


def get_law(law_id: str) -> LawSource:
    try:
        return LAWS_BY_ID[law_id]
    except KeyError as exc:
        known = ", ".join(LAWS_BY_ID)
        raise KeyError(f"Lei desconhecida: {law_id!r}. Conhecidas: {known}") from exc
