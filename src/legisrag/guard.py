"""Validação pós-geração: a resposta só é aceita se estiver presa aos trechos recuperados."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from legisrag.models import Chunk
from legisrag.prompting import SEM_BASE_TOKEN

_CITE = re.compile(r"\[(\d{1,2})\]")
_URL = re.compile(r"https?://[^\s\])>\"']+", re.I)
_ART_REF = re.compile(r"\bart(?:igo)?s?\.?\s*(\d{1,3})", re.I)
# Números que seguem "art."/"arts." numa lista: "arts. 10 e 11", "arts. 5º, 170".
_ART_LIST = re.compile(r"\barts?\.?\s*((?:\d{1,3}\D{0,12}){1,6})", re.I)
MAX_CHARS = 4000


@dataclass(slots=True)
class GuardResult:
    aceita: bool
    motivo: str
    citados: list[int] = field(default_factory=list)
    recusa_do_modelo: bool = False


def _allowed_articles(trechos: Sequence[Chunk]) -> set[str]:
    allowed = {c.artigo.split("-")[0] for c in trechos}
    for chunk in trechos:
        for match in _ART_LIST.finditer(chunk.texto):
            allowed.update(re.findall(r"\d{1,3}", match.group(1)))
    return allowed


def validate_answer(resposta: str, trechos: Sequence[Chunk]) -> GuardResult:  # noqa: PLR0911
    texto = resposta.strip()
    if not texto or SEM_BASE_TOKEN in texto:
        return GuardResult(False, "o modelo não encontrou base nos trechos", recusa_do_modelo=True)
    if len(texto) > MAX_CHARS:
        return GuardResult(False, "resposta longa demais")

    citados = sorted({int(n) for n in _CITE.findall(texto)})
    if not citados:
        return GuardResult(False, "a resposta não cita nenhum trecho")
    fora = [n for n in citados if not 1 <= n <= len(trechos)]
    if fora:
        return GuardResult(False, f"a resposta cita trechos inexistentes: {fora}", citados)

    urls_permitidas = {c.url for c in trechos} | {c.url.split("#")[0] for c in trechos}
    for url in _URL.findall(texto):
        if url.rstrip(".,;") not in urls_permitidas:
            return GuardResult(
                False, "a resposta contém link que não é das fontes oficiais", citados
            )

    permitidos = _allowed_articles(trechos)
    for numero in _ART_REF.findall(texto):
        if numero not in permitidos:
            return GuardResult(
                False, f"a resposta menciona o art. {numero}, ausente dos trechos", citados
            )
    return GuardResult(True, "resposta sustentada pelos trechos citados", citados)
