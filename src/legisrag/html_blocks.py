"""Limpeza: HTML do Planalto -> blocos de texto, marcando o que aparece riscado."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urljoin

from bs4 import BeautifulSoup, Tag
from bs4.element import Comment, NavigableString

from legisrag.text import decode_html, normalize_ws

_STRIKE_TAGS = frozenset({"strike", "s", "del"})
_LINE_THROUGH = re.compile(r"line-through", re.I)
_CENTER = re.compile(r"text-align\s*:\s*center", re.I)
# Trechos riscados minúsculos dentro de texto vigente (ex.: "§ 1<s>º</s>") são artefatos de edição.
_MIN_STRUCK_FRAGMENT = 3
STRUCK_BLOCK_RATIO = 0.6


@dataclass(slots=True)
class Block:
    """Um parágrafo HTML (<p>) do texto oficial."""

    text: str
    struck_ratio: float
    centered: bool
    anchors: list[str] = field(default_factory=list)
    links: dict[str, str] = field(default_factory=dict)

    @property
    def is_struck(self) -> bool:
        return self.struck_ratio >= STRUCK_BLOCK_RATIO


def _is_struck(node: NavigableString, stop: Tag) -> bool:
    parent = node.parent
    while parent is not None and parent is not stop:
        if parent.name in _STRIKE_TAGS:
            return True
        style = parent.get("style")
        if isinstance(style, str) and _LINE_THROUGH.search(style):
            return True
        parent = parent.parent
    return False


def _is_centered(p: Tag) -> bool:
    align = p.get("align")
    style = p.get("style")
    return (isinstance(align, str) and align.lower() == "center") or (
        isinstance(style, str) and bool(_CENTER.search(style))
    )


def _block_from_p(p: Tag, base_url: str) -> Block | None:
    pieces: list[tuple[str, bool]] = []
    for node in p.descendants:
        if isinstance(node, Comment) or not isinstance(node, NavigableString):
            if isinstance(node, Tag) and node.name == "br":
                pieces.append(("\n", False))
            continue
        pieces.append((str(node), _is_struck(node, p)))

    full = normalize_ws("".join(text for text, _ in pieces))
    if not full:
        return None
    struck_chars = sum(len(t.strip()) for t, s in pieces if s)
    total_chars = sum(len(t.strip()) for t, _ in pieces) or 1
    ratio = struck_chars / total_chars

    if ratio >= STRUCK_BLOCK_RATIO:
        text = full
    else:
        kept = [t for t, s in pieces if not s or len(normalize_ws(t)) < _MIN_STRUCK_FRAGMENT]
        text = normalize_ws("".join(kept))

    anchors: list[str] = []
    links: dict[str, str] = {}
    for a in p.find_all("a"):
        name = a.get("name")
        if isinstance(name, str) and name.strip():
            anchors.append(name.strip())
        href = a.get("href")
        label = normalize_ws(a.get_text())
        if isinstance(href, str) and label:
            links[label] = urljoin(base_url, href)

    return Block(
        text=text,
        struck_ratio=ratio,
        centered=_is_centered(p),
        anchors=anchors,
        links=links,
    )


def extract_blocks(raw: bytes, base_url: str) -> list[Block]:
    soup = BeautifulSoup(decode_html(raw), "lxml")
    blocks: list[Block] = []
    for p in soup.find_all("p"):
        block = _block_from_p(p, base_url)
        if block is not None:
            blocks.append(block)
    return blocks
