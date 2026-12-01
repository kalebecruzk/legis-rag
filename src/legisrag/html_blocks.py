"""Limpeza: HTML do Planalto -> blocos de texto, marcando o que aparece riscado.

O HTML do Planalto tem tags fora de ordem (``<p></font>``, ``<font><p>`` sem fechamento),
o que faz parsers que reconstroem a árvore reagruparem parágrafos de forma imprevisível.
Por isso a leitura é linear (streaming): cada ``<p>`` abre um bloco, e o estado de
"riscado" segue as tags ``<strike>``, ``<s>``, ``<del>`` e ``text-decoration: line-through``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin

from legisrag.annotations import is_annotation_only
from legisrag.text import decode_html, normalize_ws

_STRIKE_TAGS = frozenset({"strike", "s", "del"})
_BOUNDARY_TAGS = frozenset({"p", "div", "blockquote", "table", "tr", "td", "li", "h1", "h2", "h3"})
_SKIP_TAGS = frozenset({"script", "style", "head", "title"})
_LINE_THROUGH = re.compile(r"line-through", re.I)
_CENTER = re.compile(r"text-align\s*:\s*center", re.I)
# Trechos riscados minúsculos dentro de texto vigente (ex.: "§ 1<s>º</s>") são artefatos de edição.
_MIN_STRUCK_FRAGMENT = 3
STRUCK_BLOCK_RATIO = 0.6
# Uma quebra de linha (<br>) só separa blocos quando a linha seguinte começa um dispositivo.
_UNIT_START = re.compile(
    r"^(Art\.?\s*\d|§\s*\d|Par[áa]grafo\s+[úu]nico|[IVXLC]+(?:\s*-\s*[A-Z])?\s*[-–—]\s|[a-z]\)\s)"
)
_BREAK = "\x00"


@dataclass(slots=True)
class Block:
    """Um parágrafo do texto oficial."""

    text: str
    struck_ratio: float
    centered: bool
    quoted: bool = False
    anchors: list[str] = field(default_factory=list)
    links: dict[str, str] = field(default_factory=dict)
    current_only_annotations: bool = False

    @property
    def is_struck(self) -> bool:
        return self.struck_ratio >= STRUCK_BLOCK_RATIO or self.current_only_annotations


@dataclass(slots=True)
class _RawBlock:
    pieces: list[tuple[str, bool]] = field(default_factory=list)
    anchors: list[tuple[int, str]] = field(default_factory=list)
    links: list[tuple[int, str, str]] = field(default_factory=list)
    centered: bool = False
    quoted: bool = False


def _is_centered(attrs: dict[str, str | None]) -> bool:
    align = attrs.get("align") or ""
    style = attrs.get("style") or ""
    return align.lower() == "center" or bool(_CENTER.search(style))


class _Stream(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[_RawBlock] = []
        self.current = _RawBlock()
        self.strike_depth = 0
        self.line_through: list[str] = []
        self.skip_depth = 0
        self.quote_depth = 0
        self.link: tuple[int, str] | None = None

    @property
    def struck(self) -> bool:
        return self.strike_depth > 0 or bool(self.line_through)

    def _flush(self, centered: bool = False) -> None:
        if any(text.strip() for text, _ in self.current.pieces):
            self.blocks.append(self.current)
        self.current = _RawBlock(centered=centered, quoted=self.quote_depth > 0)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr = dict(attrs)
        if tag in _SKIP_TAGS:
            self.skip_depth += 1
            return
        if tag == "blockquote":
            self.quote_depth += 1
        if tag in _BOUNDARY_TAGS:
            self.link = None
            self._flush(centered=_is_centered(attr))
        elif tag == "br":
            self.current.pieces.append((_BREAK, False))
        if tag in _STRIKE_TAGS:
            self.strike_depth += 1
        if _LINE_THROUGH.search(attr.get("style") or ""):
            self.line_through.append(tag)
        if tag == "a":
            name = (attr.get("name") or "").strip()
            if name:
                self.current.anchors.append((len(self.current.pieces), name))
            href = attr.get("href")
            if href:
                self.link = (len(self.current.pieces), href)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "br":
            self.current.pieces.append((_BREAK, False))
        elif tag == "a":
            self.handle_starttag(tag, attrs)
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP_TAGS:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if tag in _STRIKE_TAGS:
            self.strike_depth = max(0, self.strike_depth - 1)
        if tag in self.line_through:
            idx = len(self.line_through) - 1 - self.line_through[::-1].index(tag)
            del self.line_through[idx]
        if tag == "a" and self.link is not None:
            start, href = self.link
            label = normalize_ws("".join(t for t, _ in self.current.pieces[start:] if t != _BREAK))
            self.current.links.append((start, href, label))
            self.link = None
        if tag in _BOUNDARY_TAGS:
            self.link = None
            if tag == "blockquote":
                self.quote_depth = max(0, self.quote_depth - 1)
            self._flush()

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        self.current.pieces.append((data, self.struck))

    def close(self) -> None:
        super().close()
        self._flush()


def _split_lines(raw: _RawBlock) -> list[_RawBlock]:
    """Separa, num mesmo <p>, dispositivos distintos divididos por <br>."""
    parts: list[_RawBlock] = [_RawBlock(centered=raw.centered, quoted=raw.quoted)]
    offsets = [0]
    for i, (text, struck) in enumerate(raw.pieces):
        if text == _BREAK:
            rest = normalize_ws("".join(t for t, _ in raw.pieces[i + 1 :] if t != _BREAK)[:80])
            if _UNIT_START.match(rest) and any(t.strip() for t, _ in parts[-1].pieces):
                parts.append(_RawBlock(centered=raw.centered, quoted=raw.quoted))
                offsets.append(i + 1)
                continue
            parts[-1].pieces.append(("\n", False))
            continue
        parts[-1].pieces.append((text, struck))
    for name_pos, name in raw.anchors:
        idx = max(k for k, off in enumerate(offsets) if off <= name_pos)
        parts[idx].anchors.append((name_pos - offsets[idx], name))
    for pos, href, label in raw.links:
        idx = max(k for k, off in enumerate(offsets) if off <= pos)
        parts[idx].links.append((pos - offsets[idx], href, label))
    return parts


def _finish(raw: _RawBlock, base_url: str) -> Block | None:
    pieces = raw.pieces
    full = normalize_ws("".join(text for text, _ in pieces))
    if not full:
        return None
    struck_chars = sum(len(t.strip()) for t, s in pieces if s)
    total_chars = sum(len(t.strip()) for t, _ in pieces) or 1
    ratio = struck_chars / total_chars

    kept = [t for t, s in pieces if not s or len(normalize_ws(t)) < _MIN_STRUCK_FRAGMENT]
    current = normalize_ws("".join(kept))
    annotations_only = ratio > 0 and (not current or is_annotation_only(current))
    text = full if ratio >= STRUCK_BLOCK_RATIO or annotations_only else current

    return Block(
        text=text,
        struck_ratio=ratio,
        centered=raw.centered,
        quoted=raw.quoted,
        anchors=[name for _, name in raw.anchors],
        links=_link_labels(raw, base_url),
        current_only_annotations=annotations_only,
    )


def _link_labels(raw: _RawBlock, base_url: str) -> dict[str, str]:
    return {label: urljoin(base_url, href) for _, href, label in raw.links if label}


def extract_blocks(raw: bytes, base_url: str) -> list[Block]:
    stream = _Stream()
    stream.feed(decode_html(raw))
    stream.close()
    blocks: list[Block] = []
    for raw_block in stream.blocks:
        for part in _split_lines(raw_block):
            block = _finish(part, base_url)
            if block is not None:
                blocks.append(block)
    return blocks
