"""Garante que todo texto jurídico exibido existe, literalmente, na página coletada do Planalto."""

from __future__ import annotations

from dataclasses import dataclass

from legisrag.models import Lei
from legisrag.text import flatten_html


@dataclass(frozen=True, slots=True)
class Divergencia:
    lei: str
    local: str
    trecho: str

    def __str__(self) -> str:
        return f"{self.lei} {self.local}: trecho ausente da fonte -> {self.trecho[:120]!r}"


def _missing(texto: str, fonte: str) -> list[str]:
    return [linha for linha in texto.split("\n") if linha and linha not in fonte]


def verify_law(lei: Lei, raw: bytes) -> list[Divergencia]:
    """Compara cada texto vigente e cada redação anterior com o texto corrido da fonte."""
    fonte = flatten_html(raw)
    problemas: list[Divergencia] = []
    for artigo in lei.artigos:
        for d in artigo.dispositivos():
            local = f"{artigo.rotulo} {d.rotulo}"
            problemas.extend(Divergencia(lei.sigla, local, t) for t in _missing(d.texto, fonte))
            for i, versao in enumerate(d.versoes_anteriores, start=1):
                problemas.extend(
                    Divergencia(lei.sigla, f"{local} (redação anterior {i})", t)
                    for t in _missing(versao.texto, fonte)
                )
    return problemas
