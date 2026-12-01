"""Gera DATA_SOURCES.md a partir do manifesto de coleta."""

from __future__ import annotations

from legisrag.collect import Manifest
from legisrag.models import Lei

HEADER = """# Fontes de dados

<!-- Arquivo gerado por `legisrag sources`. Não edite à mão: rode `make sources`. -->

Todo texto jurídico do LegisRAG vem exclusivamente das páginas oficiais do Planalto
(planalto.gov.br), de domínio público (Lei nº 9.610/1998, art. 8º, IV). O HTML coletado
fica versionado em `data/raw/` e o sha256 abaixo permite conferir que não foi alterado.

"Versão" indica a norma alteradora mais recente citada nas notas editoriais do próprio
texto do Planalto ("Redação dada por", "Incluído por", "Revogado por"). Medidas provisórias
podem aparecer mesmo quando perderam a eficácia; o Planalto marca esses trechos como riscados.

| Lei | Norma | URL oficial | Coletado em (UTC) | Versão | sha256 |
|---|---|---|---|---|---|
"""


def sync_manifest(manifest: Manifest, leis: dict[str, Lei]) -> Manifest:
    """Recalcula os campos derivados do texto (versão e última norma) com o parser atual."""
    entries = []
    for entry in manifest.leis:
        lei = leis[entry.id]
        ultima = lei.normas_alteradoras[-1].norma if lei.normas_alteradoras else None
        entries.append(
            entry.model_copy(update={"versao": lei.versao, "ultima_norma_alteradora": ultima})
        )
    return Manifest(leis=entries)


def render(manifest: Manifest, leis: dict[str, Lei]) -> str:
    rows = []
    for entry in manifest.leis:
        rows.append(
            f"| {entry.sigla} | {entry.titulo_oficial} | <{entry.url}> | {entry.coletado_em} "
            f"| {leis[entry.id].versao} | `{entry.sha256[:16]}…` |"
        )
    details = []
    for entry in manifest.leis:
        lei = leis[entry.id]
        normas = "; ".join(n.norma for n in lei.normas_alteradoras) or "nenhuma"
        vigentes = sum(1 for a in lei.artigos if a.situacao == "vigente")
        problemas = "".join(f"  - {p}\n" for p in lei.inconsistencias_fonte)
        if problemas:
            problemas = "- Inconsistências na fonte (consideramos a norma do link):\n" + problemas
        details.append(
            f"### {entry.sigla} - {lei.nome}\n\n"
            f"- Arquivo: `data/raw/{entry.id}.html` "
            f"({entry.bytes} bytes, sha256 `{entry.sha256}`)\n"
            f"- Artigos extraídos: {len(lei.artigos)} ({vigentes} vigentes)\n"
            f"- Normas alteradoras citadas no texto: {normas}\n" + problemas
        )
    return HEADER + "\n".join(rows) + "\n\n## Detalhes\n\n" + "\n".join(details)
