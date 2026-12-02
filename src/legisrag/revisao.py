"""Revisão humana do conjunto de ouro (CSV) e partição fixa em calibração e relatório."""

from __future__ import annotations

import csv
import io
import json
import random
import unicodedata
from collections.abc import Mapping, Sequence
from pathlib import Path

from pydantic import BaseModel

from legisrag.evaluation import PENDENTE, ItemOuro
from legisrag.models import Lei

COLUNAS = ["id", "pergunta", "tipo", "lei", "artigo", "paragrafo", "link_oficial", "status"]
TIPOS = {"escopo": "dentro do escopo", "fora_do_escopo": "fora do escopo"}
SEPARADOR = " | "
REVISADA = "revisada"
DESCARTADA = "descartada"
STATUS_VALIDOS = {"", "pendente", REVISADA, DESCARTADA}
REVISADA_NO_CSV = "revisada por humano (CSV)"

SEMENTE = 20261201
FRACAO_CALIBRACAO = 0.5


def _norm(status: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", status).encode("ascii", "ignore").decode()
    return sem_acento.strip().lower()


def _colunas_artigos(item: ItemOuro, leis: Mapping[str, Lei]) -> dict[str, str]:
    siglas, artigos, paragrafos, links = [], [], [], []
    for esperado in item.esperados:
        lei_id, numero = esperado.split(":")
        lei = leis[lei_id]
        artigo = lei.artigo(numero)
        siglas.append(lei.sigla)
        artigos.append(artigo.rotulo)
        paragrafos.append("artigo inteiro")
        links.append(f"{lei.url}#{artigo.ancora}" if artigo.ancora else lei.url)
    return {
        "lei": SEPARADOR.join(siglas),
        "artigo": SEPARADOR.join(artigos),
        "paragrafo": SEPARADOR.join(paragrafos),
        "link_oficial": SEPARADOR.join(links),
    }


def render_csv(
    gold: Sequence[ItemOuro], leis: Mapping[str, Lei], status: Mapping[str, str] | None = None
) -> str:
    """CSV de revisão; preserva a coluna ``status`` já preenchida (por id)."""
    status = status or {}
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=COLUNAS, lineterminator="\n")
    writer.writeheader()
    for item in gold:
        writer.writerow(
            {
                "id": item.id,
                "pergunta": item.pergunta,
                "tipo": TIPOS[item.tipo],
                **_colunas_artigos(item, leis),
                "status": status.get(item.id, ""),
            }
        )
    return out.getvalue()


def load_status(path: Path) -> dict[str, str]:
    """Lê a coluna ``status`` do CSV: vazio/pendente, ``revisada`` ou ``descartada``."""
    if not path.exists():
        return {}
    status: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for linha in csv.DictReader(f):
            valor = (linha.get("status") or "").strip()
            if _norm(valor) not in STATUS_VALIDOS:
                raise ValueError(
                    f"{path.name}, pergunta {linha['id']}: status “{valor}” inválido "
                    "(use vazio, pendente, revisada ou descartada)"
                )
            status[linha["id"]] = valor
    return status


class Conjunto(BaseModel):
    itens: list[ItemOuro]
    descartadas: list[str]


def apply_review(gold: Sequence[ItemOuro], status: Mapping[str, str]) -> Conjunto:
    """Remove as perguntas descartadas e marca como revisadas as aprovadas no CSV."""
    desconhecidas = set(status) - {g.id for g in gold}
    if desconhecidas:
        raise ValueError(f"IDs do CSV fora do conjunto de ouro: {sorted(desconhecidas)}")
    itens, descartadas = [], []
    for item in gold:
        valor = _norm(status.get(item.id, ""))
        if valor == DESCARTADA or _norm(item.revisao) == DESCARTADA:
            descartadas.append(item.id)
            continue
        revisado = valor == REVISADA
        itens.append(item.model_copy(update={"revisao": REVISADA_NO_CSV}) if revisado else item)
    return Conjunto(itens=itens, descartadas=descartadas)


def load_review(gold: Sequence[ItemOuro], csv_path: Path) -> Conjunto:
    return apply_review(gold, load_status(csv_path))


def split(gold: Sequence[ItemOuro], semente: int = SEMENTE) -> dict[str, list[str]]:
    """Partição estratificada por tipo, sem sobreposição e reprodutível pela semente."""
    rng = random.Random(semente)  # noqa: S311 - partição reprodutível, não criptografia
    particao: dict[str, list[str]] = {"calibracao": [], "relatorio": []}
    for tipo in sorted(TIPOS):
        ids = sorted(g.id for g in gold if g.tipo == tipo)
        rng.shuffle(ids)
        corte = round(len(ids) * FRACAO_CALIBRACAO)
        particao["calibracao"] += ids[:corte]
        particao["relatorio"] += ids[corte:]
    return {nome: sorted(ids) for nome, ids in particao.items()}


def render_split(gold: Sequence[ItemOuro], semente: int = SEMENTE) -> str:
    dados = {"semente": semente, "fracao_calibracao": FRACAO_CALIBRACAO, **split(gold, semente)}
    return json.dumps(dados, ensure_ascii=False, indent=2) + "\n"


def load_split(path: Path) -> dict[str, set[str]]:
    dados = json.loads(path.read_text(encoding="utf-8"))
    return {nome: set(dados[nome]) for nome in ("calibracao", "relatorio")}


class StatusRevisao(BaseModel):
    total: int
    revisadas: int
    pendentes: int
    descartadas: int


def review_status(gold: Sequence[ItemOuro], csv_path: Path) -> StatusRevisao:
    conjunto = load_review(gold, csv_path)
    pendentes = sum(1 for i in conjunto.itens if i.revisao == PENDENTE)
    return StatusRevisao(
        total=len(gold),
        revisadas=len(conjunto.itens) - pendentes,
        pendentes=pendentes,
        descartadas=len(conjunto.descartadas),
    )


INICIO_STATUS = "<!-- status-avaliacao:inicio (gerado por `make revisao`) -->"
FIM_STATUS = "<!-- status-avaliacao:fim -->"


def render_status_block(s: StatusRevisao) -> str:
    return (
        f"{INICIO_STATUS}\n"
        f"| Perguntas no conjunto de ouro | Revisadas por humano | Pendentes | Descartadas |\n"
        f"|---|---|---|---|\n"
        f"| {s.total} | {s.revisadas} | {s.pendentes} | {s.descartadas} |\n"
        f"{FIM_STATUS}"
    )


def replace_status_block(texto: str, bloco: str) -> str:
    inicio, fim = texto.index(INICIO_STATUS), texto.index(FIM_STATUS) + len(FIM_STATUS)
    return texto[:inicio] + bloco + texto[fim:]
