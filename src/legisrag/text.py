"""Normalização de texto compartilhada entre a limpeza e a verificação contra a fonte."""

from __future__ import annotations

import html
import re

_WS = re.compile(r"[\s\u00a0\u200b\ufeff]+")
_DROP_BLOCKS = re.compile(r"<(script|style|head)\b.*?</\1\s*>|<!--.*?-->", re.I | re.S)
_BR = re.compile(r"<br\s*/?>", re.I)
_TAG = re.compile(r"<[^>]+>")


def normalize_ws(text: str) -> str:
    return _WS.sub(" ", text).strip()


def decode_html(raw: bytes) -> str:
    """Planalto publica em windows-1252; aceita UTF-8 quando for o caso."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def flatten_html(raw: bytes) -> str:
    """Texto corrido da página, extraído só com regex (independente do parser estrutural)."""
    doc = _DROP_BLOCKS.sub(" ", decode_html(raw))
    doc = _BR.sub(" ", doc)
    return normalize_ws(html.unescape(_TAG.sub("", doc)))
