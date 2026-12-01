"""Gera unidades de recuperação a partir da árvore de dispositivos.

Regra: cada caput e cada parágrafo vira um trecho, levando junto seus incisos e alíneas.
Só quando o dispositivo inteiro passa de ``max_chars`` ele é dividido, e mesmo assim pela
estrutura (um trecho por filho, com o texto do pai como contexto), nunca por tamanho cego.
"""

from __future__ import annotations

from urllib.parse import quote

from legisrag.models import (
    Artigo,
    Chunk,
    Dispositivo,
    HistoricoDispositivo,
    Lei,
    Situacao,
    TipoAnotacao,
    TipoDispositivo,
)

DEFAULT_MAX_CHARS = 1800
_CONTEXT_CHARS = 300
_INDEXABLE = {Situacao.VIGENTE}


def _short(text: str, limit: int = _CONTEXT_CHARS) -> str:
    text = text.replace("\n", " ")
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _render(node: Dispositivo) -> str:
    parts = [node.texto]
    parts.extend(_render(f) for f in node.filhos if f.situacao in _INDEXABLE)
    return "\n".join(p for p in parts if p)


def _altered(node: Dispositivo) -> bool:
    return node.alterado or any(_altered(f) for f in node.filhos if f.situacao in _INDEXABLE)


_ALTERING = {
    TipoAnotacao.REDACAO_DADA,
    TipoAnotacao.INCLUIDO,
    TipoAnotacao.REVOGADO,
    TipoAnotacao.RENUMERADO,
}


def _history(
    lei: Lei, artigo: Artigo, path: list[Dispositivo], recursive: bool
) -> list[HistoricoDispositivo]:
    node = path[-1]
    out: list[HistoricoDispositivo] = []
    if node.alterado:
        out.append(
            HistoricoDispositivo(
                citacao=citation(lei, artigo, path),
                texto_atual=node.texto,
                anotacoes=[a for a in node.anotacoes if a.tipo in _ALTERING],
                versoes_anteriores=node.versoes_anteriores,
            )
        )
    if recursive:
        for filho in node.filhos:
            if filho.situacao in _INDEXABLE:
                out.extend(_history(lei, artigo, [*path, filho], recursive=True))
    return out


def article_label_short(artigo: Artigo) -> str:
    return "art." + artigo.rotulo.removeprefix("Art.")


def citation(lei: Lei, artigo: Artigo, path: list[Dispositivo]) -> str:
    """Citação usual: "LGPD, art. 7º, § 3º", "LGPD, art. 5º, XIX", "CDC, art. 6º, caput"."""
    parts = [lei.sigla, article_label_short(artigo)]
    nodes = path[1:] if len(path) > 1 and path[0].tipo is TipoDispositivo.CAPUT else path
    for node in nodes:
        parts.append("parágrafo único" if node.rotulo == "Parágrafo único" else node.rotulo)
    return ", ".join(parts)


def anchor_url(lei: Lei, artigo: Artigo, node: Dispositivo) -> str:
    anchor = node.ancora or artigo.ancora
    return f"{lei.url}#{quote(anchor, safe='')}" if anchor else lei.url


def _node_id(lei: Lei, artigo: Artigo, path: list[Dispositivo]) -> str:
    codes = {
        TipoDispositivo.CAPUT: "caput",
        TipoDispositivo.PARAGRAFO: "par",
        TipoDispositivo.INCISO: "inc",
        TipoDispositivo.ALINEA: "ali",
        TipoDispositivo.ITEM: "item",
    }
    segs = []
    for node in path:
        rotulo = "unico" if node.rotulo == "Parágrafo único" else node.rotulo
        rotulo = rotulo.replace("§ ", "").replace("º", "").replace(" ", "-").lower()
        segs.append(
            codes[node.tipo]
            if node.tipo is TipoDispositivo.CAPUT
            else f"{codes[node.tipo]}{rotulo}"
        )
    return f"{lei.id}:art{artigo.numero}:" + ":".join(segs)


def chunk_law(lei: Lei, max_chars: int = DEFAULT_MAX_CHARS) -> list[Chunk]:
    chunks: list[Chunk] = []
    for artigo in lei.artigos:
        if artigo.situacao not in _INDEXABLE:
            continue
        header = " > ".join(artigo.estrutura)
        base_ctx = f"{lei.sigla} - {lei.nome} ({lei.titulo_oficial})"
        if header:
            base_ctx += f" | {header}"
        base_ctx += f" | {artigo.rotulo}"
        tops = [artigo.caput, *artigo.paragrafos]
        for top in tops:
            if top.situacao not in _INDEXABLE:
                continue
            ctx = base_ctx
            if top is not artigo.caput:
                ctx += f" | Caput: {_short(artigo.caput.texto)}"
            _emit(lei, artigo, [top], ctx, max_chars, chunks)
    return chunks


def _emit(  # noqa: PLR0917
    lei: Lei,
    artigo: Artigo,
    path: list[Dispositivo],
    contexto: str,
    max_chars: int,
    out: list[Chunk],
) -> None:
    node = path[-1]
    texto = _render(node)
    children = [f for f in node.filhos if f.situacao in _INDEXABLE]
    split = len(texto) > max_chars and bool(children)
    out.append(
        Chunk(
            id=_node_id(lei, artigo, path),
            lei_id=lei.id,
            sigla=lei.sigla,
            artigo=artigo.numero,
            dispositivo=" ".join(n.rotulo for n in path),
            citacao=citation(lei, artigo, path),
            texto=node.texto if split else texto,
            contexto=contexto,
            url=anchor_url(lei, artigo, node),
            alterado=node.alterado if split else _altered(node),
            situacao=node.situacao,
            historico=_history(lei, artigo, path, recursive=not split),
        )
    )
    if split:
        child_ctx = f"{contexto} | {_short(node.texto)}"
        for child in children:
            _emit(lei, artigo, [*path, child], child_ctx, max_chars, out)
