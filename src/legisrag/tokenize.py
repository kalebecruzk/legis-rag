"""Tokenização em português para o BM25: minúsculas, sem acento, sem stopwords, com radical."""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

import Stemmer
from bm25s.stopwords import STOPWORDS_PORTUGUESE

_TOKEN = re.compile(r"[a-z0-9]+")
_ROMAN = re.compile(r"^[ivxlc]+$")


def _fold(text: str) -> str:
    # "5º" deve virar "5", não "5o" (o NFKD transforma º em "o").
    text = text.lower().translate(str.maketrans("", "", "º°ª"))
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


# Além das stopwords do bm25s, palavras interrogativas e modais comuns em perguntas.
_EXTRA = {
    "art",
    "lei",
    "inciso",
    "caput",
    "qual",
    "quais",
    "quando",
    "onde",
    "como",
    "pode",
    "podem",
    "posso",
    "deve",
    "devem",
    "devo",
    "preciso",
    "ser",
    "sao",
}
_STOPWORDS = frozenset(_fold(w) for w in STOPWORDS_PORTUGUESE) | _EXTRA


@lru_cache(maxsize=1)
def _stemmer() -> Stemmer.Stemmer:
    return Stemmer.Stemmer("portuguese")


def tokenize(text: str) -> list[str]:
    tokens = [t for t in _TOKEN.findall(_fold(text)) if t not in _STOPWORDS]
    # Algarismos romanos curtos (incisos) e números puros não passam pelo radicalizador.
    words = [t for t in tokens if not (t.isdigit() or _ROMAN.match(t))]
    stems = dict(zip(words, _stemmer().stemWords(words), strict=True))
    return [stems.get(t, t) for t in tokens]
