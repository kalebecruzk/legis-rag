"""Modo comparação de versões: o que mudou em cada dispositivo, só com texto do Planalto.

As redações anteriores vêm exclusivamente do texto riscado da página oficial coletada
(ver ``verify.verify_law``, que falha se algum texto exibido não existir na fonte).
"""

from __future__ import annotations

import difflib
from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, Field

from legisrag.chunking import anchor_url, citation
from legisrag.models import Anotacao, Artigo, Dispositivo, Lei, Situacao, TipoAnotacao
from legisrag.sources import LAWS

_ALTERING = {
    TipoAnotacao.REDACAO_DADA,
    TipoAnotacao.INCLUIDO,
    TipoAnotacao.REVOGADO,
    TipoAnotacao.RENUMERADO,
}


class Op(StrEnum):
    IGUAL = "igual"
    REMOVIDO = "removido"
    INCLUIDO = "incluido"


class TrechoDiff(BaseModel):
    op: Op
    texto: str


class Redacao(BaseModel):
    texto: str
    anotacoes: list[Anotacao] = Field(default_factory=list)
    diff_para_atual: list[TrechoDiff] = Field(default_factory=list)


class DispositivoHistorico(BaseModel):
    citacao: str
    situacao: Situacao
    texto_atual: str
    url: str
    anotacoes: list[Anotacao] = Field(default_factory=list)
    redacoes_anteriores: list[Redacao] = Field(default_factory=list)


class HistoricoArtigo(BaseModel):
    lei: str
    artigo: str
    url: str
    alterado: bool
    dispositivos: list[DispositivoHistorico]
    fonte: str = "Redações anteriores transcritas do texto riscado na página oficial do Planalto."


def comparar(anterior: str, atual: str) -> list[TrechoDiff]:
    """Diferença palavra a palavra entre duas redações."""
    a, b = anterior.split(), atual.split()
    out: list[TrechoDiff] = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.append(TrechoDiff(op=Op.IGUAL, texto=" ".join(a[i1:i2])))
            continue
        if i2 > i1:
            out.append(TrechoDiff(op=Op.REMOVIDO, texto=" ".join(a[i1:i2])))
        if j2 > j1:
            out.append(TrechoDiff(op=Op.INCLUIDO, texto=" ".join(b[j1:j2])))
    return out


def _walk(node: Dispositivo, path: list[Dispositivo]) -> list[list[Dispositivo]]:
    paths = [[*path, node]]
    for filho in node.filhos:
        paths.extend(_walk(filho, [*path, node]))
    return paths


def article_history(lei: Lei, numero: str, somente_alterados: bool = True) -> HistoricoArtigo:
    artigo: Artigo = lei.artigo(numero)
    paths: list[list[Dispositivo]] = _walk(artigo.caput, [])
    for paragrafo in artigo.paragrafos:
        paths.extend(_walk(paragrafo, []))
    dispositivos = []
    for path in paths:
        node = path[-1]
        if somente_alterados and not node.alterado:
            continue
        dispositivos.append(
            DispositivoHistorico(
                citacao=citation(lei, artigo, path),
                situacao=node.situacao,
                texto_atual=node.texto,
                url=anchor_url(lei, artigo, node),
                anotacoes=[a for a in node.anotacoes if a.tipo in _ALTERING],
                redacoes_anteriores=[
                    Redacao(
                        texto=v.texto,
                        anotacoes=v.anotacoes,
                        diff_para_atual=comparar(v.texto, node.texto) if node.texto else [],
                    )
                    for v in node.versoes_anteriores
                ],
            )
        )
    return HistoricoArtigo(
        lei=lei.sigla,
        artigo=artigo.rotulo,
        url=anchor_url(lei, artigo, artigo.caput),
        alterado=artigo.alterado,
        dispositivos=dispositivos,
    )


def load_leis(processed_dir: Path) -> dict[str, Lei]:
    leis = {}
    for law in LAWS:
        path = processed_dir / f"{law.id}.json"
        if path.exists():
            leis[law.id] = Lei.model_validate_json(path.read_text(encoding="utf-8"))
    return leis
