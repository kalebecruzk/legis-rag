"""Divisão do texto legal pela estrutura: artigo, parágrafo, inciso, alínea e item."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from legisrag.annotations import classify, make_anotacao, split_annotations
from legisrag.html_blocks import Block, extract_blocks
from legisrag.models import (
    Anotacao,
    Artigo,
    Dispositivo,
    Lei,
    NormaAlteradora,
    Situacao,
    TipoAnotacao,
    TipoDispositivo,
    VersaoAnterior,
)
from legisrag.sources import LawSource

ART_RE = re.compile(
    r"^Art\.?\s*(\d+(?:\s\d)?)\s*(?:[º°]|o(?=[\s.\-]))?\s*(?:-\s*([A-Z]{1,2})\b)?\s*\.?"
)
PAR_RE = re.compile(
    r"^(?:§\s*(\d+)\s*(?:[º°]|o(?=[\s.\-]))?\s*(?:-\s*([A-Z])\b)?\.?|(Par[áa]grafo\s+[úu]nico)\.?)"
)
INC_RE = re.compile(r"^([IVXLC]+)(?:\s*-\s*([A-Z])\b)?\s*[-–—]\s*(?=\S)")
ALI_RE = re.compile(r"^([a-z])(?:-([A-Z]))?\s*\)\s*")
ITEM_RE = re.compile(r"^(\d{1,2})\s*[.)]\s+(?=\S)")
HEADING_RE = re.compile(
    r"^(T[ÍI]TULO|CAP[ÍI]TULO|Se[çc][ãa]o|Subse[çc][ãa]o|LIVRO)\b\s*[IVXLC\d]*", re.I
)
END_RE = re.compile(r"^Bras[íi]lia\s*,", re.I)
VETADO_RE = re.compile(r"^\(?\s*vetad[oa]\s*\)?\s*[.;]?$", re.I)
REVOGADO_RE = re.compile(r"^\(?\s*revogad[oa]", re.I)
_HEADING_LEVELS = ("LIVRO", "TITULO", "CAPITULO", "SECAO", "SUBSECAO")

Key = tuple[str, ...]


def ordinal(numero: int) -> str:
    return f"{numero}º" if numero < 10 else str(numero)


def article_label(num: str, suffix: str | None) -> tuple[str, str]:
    n = int(re.sub(r"\s", "", num))
    numero = f"{n}-{suffix}" if suffix else str(n)
    rotulo = f"Art. {ordinal(n)}" + (f"-{suffix}" if suffix else "")
    return numero, rotulo


def paragraph_label(match: re.Match[str]) -> str:
    if match.group(3):
        return "Parágrafo único"
    suffix = match.group(2)
    return f"§ {ordinal(int(match.group(1)))}" + (f"-{suffix}" if suffix else "")


@dataclass(slots=True)
class _Unit:
    tipo: TipoDispositivo | None  # None = artigo
    rotulo: str
    numero: str | None = None


def classify_block(text: str) -> _Unit | None:
    if m := ART_RE.match(text):
        numero, rotulo = article_label(m.group(1), m.group(2))
        return _Unit(None, rotulo, numero)
    if m := PAR_RE.match(text):
        return _Unit(TipoDispositivo.PARAGRAFO, paragraph_label(m))
    if m := INC_RE.match(text):
        return _Unit(TipoDispositivo.INCISO, m.group(1) + (f"-{m.group(2)}" if m.group(2) else ""))
    if m := ALI_RE.match(text):
        return _Unit(TipoDispositivo.ALINEA, m.group(1) + (f"-{m.group(2)}" if m.group(2) else ""))
    if m := ITEM_RE.match(text):
        return _Unit(TipoDispositivo.ITEM, m.group(1))
    return None


def _heading_level(text: str) -> int | None:
    m = HEADING_RE.match(text)
    if not m:
        return None
    word = m.group(1).upper().translate(str.maketrans("ÍÇÃ", "ICA"))
    return _HEADING_LEVELS.index(word)


def _situacao(body: str, rotulo_len: int, anotacoes: list[Anotacao]) -> Situacao:
    rest = body[rotulo_len:].strip(" .-–—")
    if VETADO_RE.match(rest):
        return Situacao.VETADO
    if REVOGADO_RE.match(rest) or (
        not rest and any(a.tipo is TipoAnotacao.REVOGADO for a in anotacoes)
    ):
        return Situacao.REVOGADO
    return Situacao.VIGENTE


_LEVEL_ORDER = {
    TipoDispositivo.PARAGRAFO: 0,
    TipoDispositivo.INCISO: 1,
    TipoDispositivo.ALINEA: 2,
    TipoDispositivo.ITEM: 3,
}


@dataclass(slots=True)
class _Cursor:
    """Posição atual na árvore: artigo e pilha de dispositivos abertos."""

    artigo: str | None = None
    stack: list[tuple[TipoDispositivo, str]] = field(default_factory=list)

    def enter(self, tipo: TipoDispositivo, rotulo: str) -> Key:
        level = _LEVEL_ORDER[tipo]
        self.stack = [(t, r) for t, r in self.stack if _LEVEL_ORDER[t] < level]
        if tipo is TipoDispositivo.PARAGRAFO:
            self.stack = []
        self.stack.append((tipo, rotulo))
        return self.key()

    def key(self) -> Key:
        return (self.artigo or "", *(f"{t.value}:{r}" for t, r in self.stack))


@dataclass(slots=True)
class _History:
    key: Key
    versao: VersaoAnterior


class LawParser:
    def __init__(self, source: LawSource) -> None:
        self.source = source
        self.artigos: list[Artigo] = []
        self.by_key: dict[Key, Dispositivo] = {}
        self.history: list[_History] = []
        self.headings: list[str | None] = [None] * len(_HEADING_LEVELS)
        self.pending_heading: int | None = None
        self.current = _Cursor()
        self.any = _Cursor()
        self.last_node: Dispositivo | None = None
        self.last_history: _History | None = None
        self.started = False

    # -- helpers -----------------------------------------------------------------------------
    def _make(
        self, block: Block, tipo: TipoDispositivo, rotulo: str, label_len: int
    ) -> Dispositivo:
        body, anotacoes = split_annotations(block.text, block.links)
        rest = body[label_len:].strip(" .-–—")
        if REVOGADO_RE.match(rest):
            inner = rest.strip("() .")
            anotacoes.append(make_anotacao(TipoAnotacao.REVOGADO, inner))
        return Dispositivo(
            tipo=tipo,
            rotulo=rotulo,
            texto=body,
            situacao=_situacao(body, label_len, anotacoes),
            anotacoes=anotacoes,
            ancora=_best_anchor(block.anchors),
        )

    def _parent_for(self, tipo: TipoDispositivo) -> Dispositivo | None:
        """Dispositivo ao qual um inciso/alínea/item se subordina."""
        if not self.artigos:
            return None
        artigo = self.artigos[-1]
        wanted = {
            TipoDispositivo.INCISO: (TipoDispositivo.PARAGRAFO, TipoDispositivo.CAPUT),
            TipoDispositivo.ALINEA: (TipoDispositivo.INCISO,),
            TipoDispositivo.ITEM: (TipoDispositivo.ALINEA,),
        }[tipo]
        container: Dispositivo = artigo.paragrafos[-1] if artigo.paragrafos else artigo.caput
        chain = [container]
        while chain[-1].filhos:
            chain.append(chain[-1].filhos[-1])
        for node in reversed(chain):
            if node.tipo in wanted:
                return node
        return None

    # -- block handlers ----------------------------------------------------------------------
    def _heading(self, block: Block) -> bool:
        text, _ = split_annotations(block.text)
        level = _heading_level(text)
        if level is not None and block.centered and block.is_struck:
            # Cabeçalho riscado (ex.: seção criada por MP rejeitada) não altera a hierarquia.
            self.pending_heading = None
            return True
        if level is not None and block.centered:
            self.headings[level] = text
            for i in range(level + 1, len(self.headings)):
                self.headings[i] = None
            self.pending_heading = level
            return True
        if block.centered and self.pending_heading is not None and classify_block(text) is None:
            if block.is_struck or not text or text.startswith("("):
                return True
            prev = self.headings[self.pending_heading]
            self.headings[self.pending_heading] = f"{prev} - {text}" if prev else text
            self.pending_heading = None
            return True
        return False

    def _current(self, block: Block) -> None:
        # Texto entre aspas em <blockquote> (ex.: dispositivo de outra lei sendo alterado)
        # pertence ao dispositivo que o introduz; nunca vira dispositivo desta lei.
        unit = None if block.quoted else classify_block(block.text)
        if unit is None:
            if block.centered:
                return
            if self.last_node is not None:
                body, anotacoes = split_annotations(block.text, block.links)
                self.last_node.texto = f"{self.last_node.texto}\n{body}"
                self.last_node.anotacoes.extend(anotacoes)
            return
        self.pending_heading = None
        if unit.tipo is None:
            assert unit.numero is not None  # noqa: S101
            m = ART_RE.match(block.text)
            assert m is not None  # noqa: S101
            caput = self._make(block, TipoDispositivo.CAPUT, "caput", m.end())
            artigo = Artigo(
                numero=unit.numero,
                rotulo=unit.rotulo,
                caput=caput,
                estrutura=[h for h in self.headings if h],
                ancora=caput.ancora,
            )
            self.artigos.append(artigo)
            self.current = _Cursor(artigo=unit.numero)
            self.any = _Cursor(artigo=unit.numero)
            self.by_key[self.current.key()] = caput
            self.last_node = caput
            return
        if not self.artigos:
            return
        label_len = self._label_len(block.text)
        node = self._make(block, unit.tipo, unit.rotulo, label_len)
        if unit.tipo is TipoDispositivo.PARAGRAFO:
            self.artigos[-1].paragrafos.append(node)
        else:
            parent = self._parent_for(unit.tipo)
            if parent is None:
                parent = self.artigos[-1].caput
            parent.filhos.append(node)
        key = self.current.enter(unit.tipo, unit.rotulo)
        self.any.enter(unit.tipo, unit.rotulo)
        self.by_key.setdefault(key, node)
        self.last_node = node

    @staticmethod
    def _label_len(text: str) -> int:
        for pattern in (PAR_RE, INC_RE, ALI_RE, ITEM_RE):
            if m := pattern.match(text):
                return m.end()
        return 0

    def _struck(self, block: Block) -> None:
        unit = None if block.quoted else classify_block(block.text)
        body, anotacoes = split_annotations(block.text, block.links)
        if unit is None:
            if self.last_history is not None and not block.centered:
                versao = self.last_history.versao
                versao.texto = f"{versao.texto}\n{body}"
                versao.anotacoes.extend(anotacoes)
            return
        if unit.tipo is None:
            self.any = _Cursor(artigo=unit.numero)
            key = self.any.key()
        else:
            if self.any.artigo is None:
                return
            key = self.any.enter(unit.tipo, unit.rotulo)
        ancora = _best_anchor(block.anchors)
        hist = _History(key, VersaoAnterior(texto=body, anotacoes=anotacoes, ancora=ancora))
        self.history.append(hist)
        self.last_history = hist

    # -- main --------------------------------------------------------------------------------
    def feed(self, block: Block) -> bool:
        """Processa um bloco; retorna False quando o texto da lei terminou."""
        if END_RE.match(block.text):
            return not self.started
        if not self.started:
            if self._heading(block):
                return True
            if ART_RE.match(block.text) and not block.is_struck:
                self.started = True
            else:
                return True
        if self._heading(block):
            return True
        if block.is_struck:
            self._struck(block)
        else:
            self.last_history = None
            self._current(block)
        return True

    def _attach_history(self) -> None:
        for hist in self.history:
            node = self.by_key.get(hist.key)
            if node is not None:
                node.versoes_anteriores.append(hist.versao)
                continue
            self._add_revoked(hist)

    def _add_revoked(self, hist: _History) -> None:
        """Dispositivo só riscado na fonte: revogado, renumerado ou de MP não convertida."""
        artigo_num, *path = hist.key
        tipo_by_name = {t.value: t for t in TipoDispositivo}
        rotulo = path[-1].split(":", 1)[1] if path else "caput"
        tipo = tipo_by_name[path[-1].split(":", 1)[0]] if path else TipoDispositivo.CAPUT
        node = Dispositivo(
            tipo=tipo,
            rotulo=rotulo,
            texto="",
            situacao=Situacao.HISTORICO,
            versoes_anteriores=[hist.versao],
            ancora=hist.versao.ancora,
        )
        artigo = next((a for a in self.artigos if a.numero == artigo_num), None)
        if artigo is None:
            numero = artigo_num
            base, _, suffix = numero.partition("-")
            _, rotulo_art = article_label(base, suffix or None)
            node.tipo = TipoDispositivo.CAPUT
            node.rotulo = "caput"
            artigo = Artigo(numero=numero, rotulo=rotulo_art, caput=node, ancora=node.ancora)
            self.artigos.append(artigo)
        elif tipo is TipoDispositivo.PARAGRAFO:
            artigo.paragrafos.append(node)
        elif tipo is TipoDispositivo.CAPUT:
            artigo.caput.versoes_anteriores.append(hist.versao)
            return
        else:
            parent_key = (artigo_num, *path[:-1])
            parent = self.by_key.get(parent_key, artigo.caput)
            parent.filhos.append(node)
        self.by_key[hist.key] = node

    def build(self, blocks: list[Block]) -> Lei:
        for block in blocks:
            if not self.feed(block):
                break
        self._attach_history()
        normas, inconsistencias = _altering_norms(self.artigos)
        return Lei(
            id=self.source.id,
            sigla=self.source.sigla,
            nome=self.source.nome,
            titulo_oficial=self.source.titulo_oficial,
            url=self.source.url,
            artigos=sorted(self.artigos, key=_article_sort_key),
            normas_alteradoras=normas,
            inconsistencias_fonte=inconsistencias,
        )


def _best_anchor(anchors: list[str]) -> str | None:
    for anchor in anchors:
        if anchor.lower().startswith("art"):
            return anchor
    return anchors[0] if anchors else None


def _article_sort_key(artigo: Artigo) -> tuple[int, str]:
    base, _, suffix = artigo.numero.partition("-")
    return int(base), suffix


_ALTERING = {
    TipoAnotacao.REDACAO_DADA,
    TipoAnotacao.INCLUIDO,
    TipoAnotacao.REVOGADO,
    TipoAnotacao.RENUMERADO,
}


def _altering_norms(artigos: list[Artigo]) -> tuple[list[NormaAlteradora], list[str]]:
    """Normas alteradoras citadas nas notas; quando o texto da nota diverge do link, vale o link."""
    seen: dict[str, int] = {}
    inconsistencias: list[str] = []
    for artigo in artigos:
        for d in artigo.dispositivos():
            notes = list(d.anotacoes)
            for v in d.versoes_anteriores:
                notes.extend(v.anotacoes)
            for a in notes:
                if a.tipo not in _ALTERING or not a.norma or not a.ano:
                    continue
                norma = a.norma
                if a.norma_link and a.norma_link != a.norma:
                    msg = (
                        f'{artigo.rotulo}, {d.rotulo}: a nota diz "{a.texto}", '
                        f"mas o link aponta para {a.norma_link} ({a.href})."
                    )
                    if msg not in inconsistencias:
                        inconsistencias.append(msg)
                    norma = a.norma_link
                seen.setdefault(norma, a.ano)
    normas = [
        NormaAlteradora(norma=n, ano=y)
        for n, y in sorted(seen.items(), key=lambda kv: (kv[1], _norm_number(kv[0])))
    ]
    return normas, inconsistencias


def _norm_number(norma: str) -> int:
    m = re.search(r"nº\s*([\d.]+)", norma)
    return int(m.group(1).replace(".", "")) if m else 0


def parse_law(source: LawSource, raw: bytes) -> Lei:
    return LawParser(source).build(extract_blocks(raw, source.url))


__all__ = ["LawParser", "classify", "classify_block", "parse_law"]
