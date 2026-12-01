"""Notas editoriais do Planalto: "(Redação dada pela Lei nº ...)", "(Incluído pela ...)" etc."""

from __future__ import annotations

import re

from legisrag.models import Anotacao, TipoAnotacao

_KEYWORDS: tuple[tuple[re.Pattern[str], TipoAnotacao], ...] = (
    (re.compile(r"^reda[çc][ãa]o dada", re.I), TipoAnotacao.REDACAO_DADA),
    (re.compile(r"^(inclu[íi]d[oa]|acrescentad[oa]|acrescid[oa])", re.I), TipoAnotacao.INCLUIDO),
    (re.compile(r"^(revogad[oa]|suprimid[oa])", re.I), TipoAnotacao.REVOGADO),
    (re.compile(r"^renumerad[oa]", re.I), TipoAnotacao.RENUMERADO),
    (re.compile(r"^vide\b", re.I), TipoAnotacao.VIDE),
    (re.compile(r"^(vig[êe]ncia|produ[çc][ãa]o de efeitos?)", re.I), TipoAnotacao.VIGENCIA),
    (
        re.compile(
            r"^(rejeitad[oa]|regulamento|promulga[çc][ãa]o|convers[ãa]o|"
            r"mensagem de veto|declara[çc][ãa]o|ADI|ADC|eficácia|suspens)",
            re.I,
        ),
        TipoAnotacao.OUTRO,
    ),
)

# Palavras que podem aparecer soltas (link sem parênteses) no fim de um dispositivo.
_TRAILING_BARE = re.compile(r"\s*\b(Vig[êe]ncia|Regulamento|Produ[çc][ãa]o de efeitos?)\s*$", re.I)

_NORMA = re.compile(
    r"((?:Lei Complementar|Lei|Medida Provis[óo]ria|Decreto-Lei|Decreto|Emenda Constitucional)"
    r"\s+n\.?\s*[ºo°]?\.?\s*\d[\d.]*(?:-\d+)?)"
    r"\s*,?\s*(?:de\s+)?(?:(\d{1,2})[./](\d{1,2})[./](\d{2,4})|"
    r"(?:\d{1,2}\s+de\s+\w+\s+de\s+)?(\d{4}))",
    re.I,
)


def classify(inner: str) -> TipoAnotacao | None:
    for pattern, tipo in _KEYWORDS:
        if pattern.search(inner):
            return tipo
    return None


def _expand_year(raw: str) -> int:
    year = int(raw)
    if year < 100:
        year += 1900 if year > 30 else 2000
    return year


def parse_norma(texto: str) -> tuple[str | None, int | None]:
    match = _NORMA.search(texto)
    if not match:
        return None, None
    nome = re.sub(r"\s+", " ", match.group(1))
    nome = re.sub(r"\bn\.?\s*[ºo°]?\.?\s*(?=\d)", "nº ", nome, count=1, flags=re.I)
    year_raw = match.group(4) or match.group(5)
    year = _expand_year(year_raw) if year_raw else None
    return f"{nome}, de {year}" if year else nome, year


def _trailing_group(text: str) -> tuple[int, str] | None:
    """Localiza um grupo "( ... )" balanceado no fim do texto (ignorando espaços e pontuação)."""
    end = len(text.rstrip(" .;,"))
    if end == 0 or text[end - 1] != ")":
        return None
    depth = 0
    for i in range(end - 1, -1, -1):
        if text[i] == ")":
            depth += 1
        elif text[i] == "(":
            depth -= 1
            if depth == 0:
                return i, text[i + 1 : end - 1].strip()
    return None


def split_annotations(text: str, links: dict[str, str] | None = None) -> tuple[str, list[Anotacao]]:
    """Separa o corpo do dispositivo das notas editoriais no final.

    Só remove notas do fim do texto, de modo que o corpo continua sendo um trecho contíguo
    do texto oficial. "(VETADO)" e "(Revogado)" sem norma fazem parte do corpo quando são
    o próprio conteúdo do dispositivo.
    """
    links = links or {}
    body = text
    found: list[Anotacao] = []
    while True:
        bare = _TRAILING_BARE.search(body)
        if bare and bare.start() > 0:
            body = body[: bare.start()].rstrip()
            continue
        group = _trailing_group(body)
        if group is None:
            break
        start, inner = group
        tipo = classify(inner)
        if tipo is None:
            break
        prefix = body[:start].rstrip()
        if not _has_content(prefix):
            break
        norma, ano = parse_norma(inner)
        href = links.get(f"({inner})") or links.get(inner)
        found.append(Anotacao(tipo=tipo, texto=inner, norma=norma, ano=ano, href=href))
        body = prefix
    found.reverse()
    return body.strip(), found


_LABEL_ONLY = re.compile(
    r"^(Art\.?\s*\d+\s*[º°o]?(?:-[A-Z]{1,2})?\.?|§\s*\d+\s*[º°o]?(?:-[A-Z])?\.?|"
    r"Par[áa]grafo\s+[úu]nico\.?|[IVXLC]+(?:-[A-Z])?\s*[-–—]|[a-z]\))\s*[-–—]?\s*$",
    re.I,
)


def _has_content(prefix: str) -> bool:
    """Evita remover uma nota que é o próprio conteúdo, como em "§ 3º (Revogado pela Lei ...)"."""
    return bool(prefix) and not _LABEL_ONLY.match(prefix)
