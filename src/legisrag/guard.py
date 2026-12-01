"""Validação pós-geração: a resposta só é aceita se estiver presa aos trechos recuperados."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field

from legisrag.models import Chunk
from legisrag.prompting import SEM_BASE_TOKEN

_CITE = re.compile(r"\[(\d{1,2})\]")
# "art. 55-A", "arts. 10 e 11", "artigos 5º, 170": captura a lista inteira de números.
_ART_LIST = re.compile(
    r"\bart(?:igo)?s?\.?\s*((?:\d{1,3}\s*[º°o]?(?:-[A-Z])?(?:\s*(?:,|e|ou)\s*(?=\d))?)+)", re.I
)
_ART_NUM = re.compile(r"(\d{1,3})\s*[º°o]?(-[A-Z])?", re.I)
# Qualquer coisa com cara de endereço: esquema, "www." ou domínio com TLD comum.
_URL = re.compile(
    r"(?:[a-z][a-z0-9+.-]*://|www\.)[^\s\])>\"']+|"
    r"\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|net|org|io|br|info|xyz|me|ly|co|app|site)\b[^\s\])>\"']*",
    re.I,
)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-ZÀ-Ú\"“(])")
MAX_CHARS = 4000


@dataclass(slots=True)
class GuardResult:
    aceita: bool
    motivo: str
    citados: list[int] = field(default_factory=list)
    recusa_do_modelo: bool = False


def _article_refs(texto: str) -> set[str]:
    """Normaliza menções a artigos: "arts. 55-A e 56" -> {"55-A", "56"}."""
    refs: set[str] = set()
    for match in _ART_LIST.finditer(texto):
        for num, suffix in _ART_NUM.findall(match.group(1)):
            refs.add(f"{int(num)}{suffix.upper()}")
    return refs


def _allowed_articles(trechos: Sequence[Chunk]) -> set[str]:
    allowed = {c.artigo for c in trechos}
    for chunk in trechos:
        allowed |= _article_refs(chunk.texto)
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
    sem_citacao = [f for f in _SENTENCE.split(texto) if f.strip() and not _CITE.search(f)]
    if sem_citacao:
        return GuardResult(False, "há frase sem citação de trecho", citados)
    fora = [n for n in citados if not 1 <= n <= len(trechos)]
    if fora:
        return GuardResult(False, f"a resposta cita trechos inexistentes: {fora}", citados)

    urls_permitidas = {c.url for c in trechos} | {c.url.split("#")[0] for c in trechos}
    for url in _URL.findall(texto):
        if url.rstrip(".,;:") not in urls_permitidas:
            return GuardResult(
                False, "a resposta contém link que não é das fontes oficiais", citados
            )

    ausentes = sorted(_article_refs(texto) - _allowed_articles(trechos))
    if ausentes:
        return GuardResult(
            False, f"a resposta menciona o art. {ausentes[0]}, ausente dos trechos", citados
        )
    return GuardResult(True, "resposta sustentada pelos trechos citados", citados)
