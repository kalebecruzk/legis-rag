"""Varredura do limiar de recusa, com e sem reranker, no subconjunto de calibração."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from legisrag.evaluation import ItemOuro, ranked_articles, recall_at, reciprocal_rank
from legisrag.retrieval import SearchResult

SEM_RERANKER = "sem reranker"
LIMIARES = tuple(round(0.80 + 0.005 * i, 3) for i in range(17))


class Buscador(Protocol):
    def search(self, query: str, k: int = 5) -> SearchResult: ...


@dataclass(frozen=True, slots=True)
class Amostra:
    id: str
    tipo: str
    esperados: tuple[str, ...]
    ranked: tuple[str, ...]
    similaridade: float
    bm25: float


@dataclass(frozen=True, slots=True)
class Linha:
    limiar: float
    reranker: str
    recusa_correta: float
    recusa_indevida: float
    recall_1: float
    recall_5: float
    recall_5_efetivo: float
    mrr: float

    @property
    def saldo(self) -> float:
        return round(self.recusa_correta - self.recusa_indevida, 4)


def collect(buscador: Buscador, gold: Sequence[ItemOuro]) -> list[Amostra]:
    """Uma busca por pergunta; a decisão de recusa depende só das melhores pontuações."""
    amostras = []
    for item in gold:
        r = buscador.search(item.pergunta, 10)
        amostras.append(
            Amostra(
                id=item.id,
                tipo=item.tipo,
                esperados=tuple(item.esperados),
                ranked=tuple(ranked_articles(r)),
                similaridade=r.evidence.melhor_similaridade,
                bm25=r.evidence.melhor_bm25,
            )
        )
    return amostras


def _mean(values: Sequence[float]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def sweep(
    amostras: Sequence[Amostra], limiares: Sequence[float], min_bm25: float, reranker: str
) -> list[Linha]:
    escopo = [a for a in amostras if a.tipo == "escopo"]
    fora = [a for a in amostras if a.tipo == "fora_do_escopo"]
    linhas = []
    for limiar in limiares:

        def responde(a: Amostra, limiar: float = limiar) -> bool:
            return a.similaridade >= limiar and a.bm25 >= min_bm25

        linhas.append(
            Linha(
                limiar=limiar,
                reranker=reranker,
                recusa_correta=_mean([float(not responde(a)) for a in fora]),
                recusa_indevida=_mean([float(not responde(a)) for a in escopo]),
                recall_1=_mean([recall_at(a.ranked, a.esperados, 1) for a in escopo]),
                recall_5=_mean([recall_at(a.ranked, a.esperados, 5) for a in escopo]),
                recall_5_efetivo=_mean(
                    [recall_at(a.ranked, a.esperados, 5) * responde(a) for a in escopo]
                ),
                mrr=_mean([reciprocal_rank(a.ranked, a.esperados) for a in escopo]),
            )
        )
    return linhas


def recommend(linhas: Sequence[Linha], padrao: float) -> Linha:
    """Maior saldo (recusa correta − recusa indevida); empate: sem reranker, mais recall@5
    efetivo e o limiar no centro da faixa empatada (mais margem dos dois lados)."""
    melhor = max(li.saldo for li in linhas)
    empatadas = [li for li in linhas if li.saldo == melhor]
    centro = (min(li.limiar for li in empatadas) + max(li.limiar for li in empatadas)) / 2
    return max(
        empatadas,
        key=lambda li: (
            li.reranker == SEM_RERANKER,
            li.recall_5_efetivo,
            -abs(li.limiar - centro),
            -abs(li.limiar - padrao),
        ),
    )


def _f(v: float) -> str:
    return f"{v:.3f}".replace(".", ",")


def _tabela(linhas: Sequence[Linha], destaque: Linha | None = None) -> list[str]:
    out = [
        "| Limiar | Reranker | Recusa correta | Recusa indevida | recall@1 | recall@5 "
        "| recall@5 efetivo | MRR |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for li in linhas:
        marca = " **←**" if li == destaque else ""
        out.append(
            f"| {li.limiar:.3f}{marca} | {li.reranker} | {_f(li.recusa_correta)} "
            f"| {_f(li.recusa_indevida)} | {_f(li.recall_1)} | {_f(li.recall_5)} "
            f"| {_f(li.recall_5_efetivo)} | {_f(li.mrr)} |"
        )
    return out


def render(
    linhas: Sequence[Linha],
    info: dict[str, str],
    padrao: float,
    validacao: Sequence[Linha],
    tempos: Mapping[str, float] | None = None,
) -> str:
    rec = recommend(linhas, padrao)
    empatadas = sorted(
        {li.limiar for li in linhas if li.saldo == rec.saldo and li.reranker == rec.reranker}
    )
    atual = [li for li in linhas if li.limiar == padrao and li.reranker == SEM_RERANKER]
    out = [
        "# Calibração do limiar de recusa",
        "",
        "Gerado por `make calibrar`. A varredura usa **só o subconjunto de calibração**; o "
        "subconjunto de relatório fica de fora para medir a configuração escolhida sem viés.",
        "",
        *[f"- {k}: {v}" for k, v in info.items()],
        "",
        "## Como ler",
        "",
        "- **Limiar**: similaridade mínima (cosseno) do melhor trecho para responder. O padrão "
        f"atual é {padrao:.3f}; o mínimo de BM25 fica fixo no padrão.",
        "- **Recusa correta**: fração das perguntas fora do escopo que o sistema recusa "
        "(maior é melhor). **Recusa indevida**: fração das perguntas do escopo recusadas "
        "(menor é melhor).",
        "- **recall@k** e **MRR**: qualidade da ordenação, independente da recusa. **recall@5 "
        "efetivo** conta como erro a pergunta do escopo recusada.",
        "- O reranker só reordena os trechos; a decisão de recusar usa as pontuações da busca "
        "híbrida. Por isso as colunas de recusa são iguais com e sem reranker.",
        "",
        "## Varredura (subconjunto de calibração)",
        "",
        *_tabela(linhas, rec),
        "",
        "## Recomendação (a decisão é do autor; o padrão não foi alterado)",
        "",
        f"**Limiar {rec.limiar:.3f}, {rec.reranker}.** É a configuração com o maior saldo entre "
        f"recusa correta e recusa indevida ({_f(rec.recusa_correta)} − "
        f"{_f(rec.recusa_indevida)} = {_f(rec.saldo)}). Os limiares de {empatadas[0]:.3f} a "
        f"{empatadas[-1]:.3f} empatam; escolhemos o centro da faixa, que deixa a mesma margem "
        "para perguntas novas dos dois lados.",
    ]
    outros = [li for li in linhas if li.limiar == rec.limiar and li.reranker != rec.reranker]
    for o in outros:
        out += [
            "",
            f"**Reranker (`{o.reranker}`):** no mesmo limiar, melhora a ordenação (recall@1 "
            f"{_f(rec.recall_1)} → {_f(o.recall_1)}, MRR {_f(rec.mrr)} → {_f(o.mrr)}, recall@5 "
            f"{_f(rec.recall_5)} → {_f(o.recall_5)}), mas não muda a recusa.",
        ]
    if tempos:
        partes = [f"{nome}: {seg:.2f} s" for nome, seg in tempos.items()]
        out += [
            "",
            "Tempo médio por pergunta nesta máquina (CPU, sem GPU): " + "; ".join(partes) + ".",
        ]
    out += [
        "",
        "Cautela: o subconjunto de calibração é pequeno. Com poucas perguntas fora do escopo, "
        "cada uma muda a recusa correta em um degrau grande; refaça a varredura "
        "(`make calibrar`) depois da revisão humana do conjunto de ouro.",
    ]
    if atual:
        a = atual[0]
        out += [
            "",
            f"Configuração atual ({padrao:.3f}, {SEM_RERANKER}) no mesmo subconjunto: recusa "
            f"correta {_f(a.recusa_correta)}, recusa indevida {_f(a.recusa_indevida)}, "
            f"recall@5 efetivo {_f(a.recall_5_efetivo)}.",
        ]
    if validacao:
        out += [
            "",
            "## Conferência no subconjunto de relatório",
            "",
            "As mesmas métricas no subconjunto que a varredura não viu, para a configuração "
            "atual e a recomendada:",
            "",
            *_tabela(validacao),
        ]
    return "\n".join(out) + "\n"


def calibrate(
    buscadores: Mapping[str, Buscador],
    calibracao: Sequence[ItemOuro],
    relatorio: Sequence[ItemOuro],
    *,
    padrao: float,
    min_bm25: float,
    info: dict[str, str],
    limiares: Sequence[float] = LIMIARES,
) -> str:
    linhas: list[Linha] = []
    tempos: dict[str, float] = {}
    for nome, buscador in buscadores.items():
        inicio = time.perf_counter()
        amostras = collect(buscador, calibracao)
        tempos[nome] = (time.perf_counter() - inicio) / max(len(calibracao), 1)
        linhas += sweep(amostras, limiares, min_bm25, nome)
    rec = recommend(linhas, padrao)
    conferir = dict.fromkeys([(SEM_RERANKER, padrao), (rec.reranker, rec.limiar)])
    validacao = [
        linha
        for nome, limiar in conferir
        for linha in sweep(collect(buscadores[nome], relatorio), [limiar], min_bm25, nome)
    ]
    return render(linhas, info, padrao, validacao, tempos)
