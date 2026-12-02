import csv
from pathlib import Path

import pytest

from legisrag.calibracao import SEM_RERANKER, Amostra, calibrate, recommend, sweep
from legisrag.evaluation import PENDENTE, ItemOuro, load_gold
from legisrag.models import Chunk, Lei, Situacao
from legisrag.retrieval import Evidence, Hit, SearchResult
from legisrag.revisao import (
    COLUNAS,
    REVISADA_NO_CSV,
    STATUS_VALIDOS,
    apply_review,
    load_split,
    load_status,
    render_csv,
    render_split,
    render_status_block,
    replace_status_block,
    review_status,
    split,
)

ROOT = Path(__file__).parents[1]
GOLD = ROOT / "eval" / "ouro.jsonl"
CSV_PATH = ROOT / "docs" / "revisao-conjunto-ouro.csv"
PARTICAO = ROOT / "eval" / "particao.json"

ITENS = [
    ItemOuro(id="a", pergunta="qa", tipo="escopo", esperados=["lgpd:7"]),
    ItemOuro(id="b", pergunta="qb", tipo="escopo", esperados=["lgpd:8"]),
    ItemOuro(id="c", pergunta="qc", tipo="escopo", esperados=["cdc:2"], revisao="descartada"),
    ItemOuro(id="f", pergunta="qf", tipo="fora_do_escopo"),
]


def test_review_files_are_current(real_leis: dict[str, Lei]) -> None:
    gold = load_gold(GOLD)
    assert CSV_PATH.read_text(encoding="utf-8") == render_csv(
        gold, real_leis, load_status(CSV_PATH)
    )
    assert PARTICAO.read_text(encoding="utf-8") == render_split(gold)
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    bloco = render_status_block(review_status(gold, CSV_PATH))
    assert bloco in readme, "rode `make revisao` para atualizar o status no README"


def test_review_csv_columns_and_links() -> None:
    with CSV_PATH.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert list(linhas[0]) == COLUNAS
    assert [li["id"] for li in linhas] == [g.id for g in load_gold(GOLD)]
    for li in linhas:
        assert li["tipo"] in {"dentro do escopo", "fora do escopo", "ambígua"}
        links = [u for u in li["link_oficial"].split(" | ") if u]
        assert all(u.startswith("https://www.planalto.gov.br/") for u in links)
        assert (li["tipo"] == "fora do escopo") == (not links)


def test_split_is_fixed_disjoint_and_complete() -> None:
    gold = load_gold(GOLD)
    p = load_split(PARTICAO)
    assert not p["calibracao"] & p["relatorio"]
    assert p["calibracao"] | p["relatorio"] == {g.id for g in gold}
    for tipo in ("escopo", "fora_do_escopo"):
        ids = {g.id for g in gold if g.tipo == tipo}
        assert abs(len(ids & p["calibracao"]) - len(ids & p["relatorio"])) <= 1
    assert split(gold) == split(gold) != split(gold, semente=1)


def test_apply_review_discards_and_marks_reviewed(tmp_path: Path) -> None:
    conjunto = apply_review(ITENS, {"a": "Revisada", "b": "", "f": "DESCARTADA"})
    assert [i.id for i in conjunto.itens] == ["a", "b"]
    assert conjunto.descartadas == ["c", "f"]
    assert conjunto.itens[0].revisao == REVISADA_NO_CSV and conjunto.itens[1].revisao == PENDENTE
    with pytest.raises(ValueError, match="fora do conjunto"):
        apply_review(ITENS, {"zzz": "revisada"})

    path = tmp_path / "r.csv"
    path.write_text("id,status\na,revisada\nb,talvez\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inválido"):
        load_status(path)
    path.write_text("id,status\na,revisada\nb,pendente\n", encoding="utf-8")
    assert load_status(path) == {"a": "revisada", "b": "pendente"}
    assert load_status(tmp_path / "nao-existe.csv") == {}
    assert {"", "revisada", "descartada"} <= STATUS_VALIDOS

    s = review_status(ITENS, path)
    assert (s.total, s.revisadas, s.pendentes, s.descartadas) == (4, 1, 2, 1)
    texto = replace_status_block("antes\n" + render_status_block(s) + "\ndepois", "X")
    assert texto == "antes\nX\ndepois"


def _amostra(i: str, tipo: str, sim: float, ranked: tuple[str, ...] = ("lgpd:7",)) -> Amostra:
    esperados = ("lgpd:7",) if tipo == "escopo" else ()
    return Amostra(i, tipo, esperados, ranked, sim, 2.0)


def test_sweep_and_recommend() -> None:
    amostras = [
        _amostra("a", "escopo", 0.86),
        _amostra("b", "escopo", 0.84, ("cdc:1", "lgpd:7")),
        _amostra("f", "fora_do_escopo", 0.85),
    ]
    linhas = sweep(amostras, [0.80, 0.845, 0.855, 0.90], 1.0, SEM_RERANKER)
    por_limiar = {li.limiar: li for li in linhas}
    assert por_limiar[0.80].recusa_correta == 0 and por_limiar[0.80].recusa_indevida == 0
    assert por_limiar[0.855].recusa_correta == 1 and por_limiar[0.855].recusa_indevida == 0.5
    assert por_limiar[0.90].recall_5_efetivo == 0 and por_limiar[0.90].recall_5 == 1
    assert por_limiar[0.80].recall_1 == 0.5 and por_limiar[0.80].mrr == 0.75
    com = sweep(amostras, [0.855], 1.0, "rr")
    assert recommend([*linhas, *com], 0.855).reranker == SEM_RERANKER
    assert recommend(linhas, 0.855).limiar == 0.855
    faixa = sweep([_amostra("a", "escopo", 0.86)], [0.80, 0.83, 0.86, 0.90], 1.0, "x")
    assert recommend(faixa, 0.86).limiar == 0.83


class FakeBuscador:
    def __init__(self, sims: dict[str, float]) -> None:
        self.sims = sims

    def search(self, query: str, k: int = 5) -> SearchResult:
        chunk = Chunk(
            id="lgpd:7#caput",
            lei_id="lgpd",
            sigla="LGPD",
            artigo="7",
            dispositivo="caput",
            citacao="LGPD, art. 7",
            texto="Art. 7 Texto.",
            contexto="lgpd",
            url="https://www.planalto.gov.br/x.htm#art7",
            alterado=False,
            situacao=Situacao("vigente"),
        )
        hits = [Hit(chunk=chunk, score=1.0, rrf=1.0)]
        return SearchResult(query, hits, Evidence(True, "t", self.sims[query], 2.0))


def test_calibrate_renders_table_recommendation_and_holdout() -> None:
    cal = [ITENS[0], ITENS[3]]
    rel = [ITENS[1]]
    b = FakeBuscador({"qa": 0.87, "qb": 0.86, "qf": 0.83})
    md = calibrate(
        {SEM_RERANKER: b, "rr": b},
        cal,
        rel,
        padrao=0.855,
        min_bm25=1.0,
        info={"Semente": "1"},
        limiares=[0.82, 0.855],
    )
    assert "| 0.855 **←** | sem reranker |" in md
    assert "## Recomendação" in md and "o padrão não foi alterado" in md
    assert "Conferência no subconjunto de relatório" in md
    assert md.count("| 0.855 | sem reranker |") == 1
    assert "**Reranker (`rr`):**" in md and "Tempo médio por pergunta" in md


def test_cli_revisao(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, real_leis: dict[str, Lei]
) -> None:
    from typer.testing import CliRunner  # noqa: PLC0415

    from legisrag import cli  # noqa: PLC0415

    readme = tmp_path / "README.md"
    readme.write_text(
        "x\n" + render_status_block(review_status(ITENS, tmp_path / "nada.csv")) + "\ny",
        encoding="utf-8",
    )
    revisao = tmp_path / "rev.csv"
    monkeypatch.setattr(cli, "README", readme)
    monkeypatch.setattr(cli, "REVISAO_CSV", revisao)
    monkeypatch.setattr(cli, "PARTICAO", tmp_path / "p.json")
    monkeypatch.setattr(cli, "OURO", GOLD)
    runner = CliRunner()
    monkeypatch.setenv("LEGISRAG_DATA_DIR", str(tmp_path / "vazio"))
    assert runner.invoke(cli.app, ["revisao"]).exit_code == 1
    processed = tmp_path / "dados" / "processed"
    processed.mkdir(parents=True)
    for lei_id, lei in real_leis.items():
        (processed / f"{lei_id}.json").write_text(lei.model_dump_json(), encoding="utf-8")
    monkeypatch.setenv("LEGISRAG_DATA_DIR", str(tmp_path / "dados"))
    r = runner.invoke(cli.app, ["revisao"])
    assert r.exit_code == 0, r.output
    assert "0 revisadas, 94 pendentes" in r.output
    assert revisao.read_text(encoding="utf-8") == render_csv(load_gold(GOLD), real_leis)
    assert "| 94 | 0 | 94 | 0 |" in readme.read_text(encoding="utf-8")
