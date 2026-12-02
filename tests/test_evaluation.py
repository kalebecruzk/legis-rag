import json
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from typer.testing import CliRunner

from legisrag import cli
from legisrag.evaluation import (
    PENDENTE,
    ConfigAvaliacao,
    ItemOuro,
    compare,
    evaluate,
    judge,
    judge_prompt,
    load_baseline,
    load_config,
    load_gold,
    make_judge,
    recall_at,
    reciprocal_rank,
    render_markdown,
    write_baseline,
)
from legisrag.llm import LLM, FakeLLM, LLMError
from legisrag.models import Chunk, Situacao
from legisrag.retrieval import Evidence, Hit, SearchResult
from legisrag.service import Citacao, Modo, Resposta, Status

GOLD = Path(__file__).parents[1] / "eval" / "ouro.jsonl"


def _chunk(key: str) -> Chunk:
    lei, art = key.split(":")
    return Chunk(
        id=f"{key}#caput",
        lei_id=lei,
        sigla=lei.upper(),
        artigo=art,
        dispositivo="caput",
        citacao=f"{lei.upper()}, art. {art}",
        texto=f"Art. {art} Texto.",
        contexto=lei,
        url=f"https://www.planalto.gov.br/x.htm#art{art}",
        alterado=False,
        situacao=Situacao("vigente"),
    )


def _result(q: str, keys: list[str], suficiente: bool, sim: float = 0.9) -> SearchResult:
    hits = [Hit(chunk=_chunk(k), score=1.0, rrf=1.0) for k in keys]
    return SearchResult(q, hits, Evidence(suficiente, "teste", sim, 2.0))


@dataclass
class Stub:
    respostas: dict[str, tuple[list[str], bool]]
    llm: LLM | None = None
    status: Status = Status.OK
    perguntas: list[str] = field(default_factory=list)

    def search(self, pergunta: str, k: int | None = None) -> SearchResult:
        keys, ok = self.respostas[pergunta]
        return _result(pergunta, keys, ok, 0.9 if ok else 0.8)

    def ask(self, pergunta: str, k: int | None = None) -> Resposta:
        self.perguntas.append(pergunta)
        cit = Citacao(
            numero=1,
            citacao="LGPD, art. 7",
            lei="LGPD",
            artigo="7",
            dispositivo="caput",
            texto="Art. 7 Texto <b>.",
            url="https://www.planalto.gov.br/x.htm",
            alterado=False,
            relevancia=1.0,
            citado_na_resposta=True,
        )
        return Resposta(
            pergunta=pergunta,
            status=self.status,
            modo=Modo.GERACAO,
            mensagem="m",
            resposta="Resposta [1].",
            citacoes=[cit],
        )


ITENS = [
    ItemOuro(id="a", pergunta="qa", tipo="escopo", esperados=["lgpd:7"]),
    ItemOuro(
        id="b", pergunta="qb", tipo="escopo", esperados=["lgpd:8", "lgpd:9"], revisao="revisada"
    ),
    ItemOuro(id="c", pergunta="qc", tipo="escopo", esperados=["cdc:2"]),
    ItemOuro(id="f", pergunta="qf", tipo="fora_do_escopo"),
    ItemOuro(id="g", pergunta="qg", tipo="fora_do_escopo"),
]
RESPOSTAS = {
    "qa": (["lgpd:7", "lgpd:7", "lgpd:8"], True),
    "qb": (["lgpd:1", "lgpd:9", "lgpd:2", "lgpd:3", "lgpd:4", "lgpd:8"], True),
    "qc": (["cdc:3"], False),
    "qf": (["cdc:1"], False),
    "qg": (["cdc:1"], True),
}


def test_gold_set_is_valid_and_large_enough() -> None:
    gold = load_gold(GOLD)
    escopo = [g for g in gold if g.tipo == "escopo"]
    assert len(escopo) >= 60
    assert any(g.tipo == "fora_do_escopo" for g in gold)
    assert all(g.revisao == PENDENTE for g in gold)


def test_gold_expected_articles_exist_in_corpus(real_chunks: list[Chunk]) -> None:
    vigentes = {f"{c.lei_id}:{c.artigo}" for c in real_chunks if c.situacao == "vigente"}
    faltando = {e for g in load_gold(GOLD) for e in g.esperados} - vigentes
    assert not faltando


def test_gold_validation(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="sem artigos"):
        ItemOuro(id="x", pergunta="p", tipo="escopo")
    with pytest.raises(ValueError, match="não tem"):
        ItemOuro(id="x", pergunta="p", tipo="fora_do_escopo", esperados=["lgpd:1"])
    dup = tmp_path / "o.jsonl"
    linha = json.dumps({"id": "x", "pergunta": "p", "tipo": "fora_do_escopo"})
    dup.write_text(f"{linha}\n\n{linha}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="repetidos"):
        load_gold(dup)


def test_rank_metrics() -> None:
    assert recall_at(["a", "b", "c"], ["b", "z"], 1) == 0
    assert recall_at(["a", "b", "c"], ["b", "z"], 2) == 0.5
    assert reciprocal_rank(["a", "b"], ["b"]) == 0.5
    assert reciprocal_rank(["a"], ["b"]) == 0


def test_evaluate_retrieval_only() -> None:
    svc = Stub(RESPOSTAS)
    rel = evaluate(svc, ITENS, {"modelo": "hash"})
    m = rel.metricas
    assert m["recall@1"] == pytest.approx(round(1 / 3, 4))
    assert m["recall@5"] == pytest.approx(round((1 + 0.5) / 3, 4))
    assert m["recall@10"] == pytest.approx(round(2 / 3, 4))
    assert m["mrr"] == pytest.approx(round((1 + 0.5) / 3, 4))
    assert m["recusa_correta"] == 0.5
    assert m["resposta_no_escopo"] == pytest.approx(round(2 / 3, 4))
    assert "respostas_validas" not in m and "fidelidade" not in m
    assert rel.pendentes_revisao == 4
    assert rel.itens[0].recuperados == ["lgpd:7", "lgpd:8"]
    assert svc.perguntas == []


def test_evaluate_with_llm_and_judge() -> None:
    svc = Stub(RESPOSTAS, llm=FakeLLM())
    rel = evaluate(svc, ITENS, juiz=FakeLLM(resposta="SUSTENTADA"))
    assert svc.perguntas == ["qa", "qb"]
    assert rel.metricas["respostas_validas"] == 1.0
    assert rel.metricas["fidelidade"] == 1.0
    svc_ruim = Stub(RESPOSTAS, llm=FakeLLM(), status=Status.SEM_BASE_LEGAL)
    rel = evaluate(svc_ruim, ITENS, juiz=FakeLLM(resposta="SUSTENTADA"))
    assert rel.metricas["respostas_validas"] == 0.0
    assert "fidelidade" not in rel.metricas


class Quebrado:
    name = "quebrado"

    def complete(self, system: str, user: str) -> str:
        raise LLMError("fora do ar")


def test_judge_verdicts_and_prompt_escaping() -> None:
    resposta = Stub(RESPOSTAS).ask("qa")
    assert judge(FakeLLM(resposta=" sustentada\n"), resposta)
    assert not judge(FakeLLM(resposta="NAO_SUSTENTADA"), resposta)
    assert not judge(FakeLLM(resposta="talvez"), resposta)
    assert not judge(Quebrado(), resposta)
    prompt = judge_prompt(resposta)
    assert "&lt;b&gt;" in prompt and "<resposta>Resposta [1].</resposta>" in prompt


def test_make_judge_env() -> None:
    assert make_judge({}) is None
    assert isinstance(make_judge({"LEGISRAG_LLM_PROVIDER": "fake"}), FakeLLM)
    juiz = make_judge({"LEGISRAG_JUIZ_PROVIDER": "fake", "LEGISRAG_LLM_PROVIDER": ""})
    assert isinstance(juiz, FakeLLM)


def test_compare_flags_only_watched_drops() -> None:
    cfg = ConfigAvaliacao(max_queda=0.02, vigiadas=["mrr", "recusa_correta", "fidelidade"])
    atual = {"mrr": 0.80, "recall@1": 0.10, "recusa_correta": 0.99}
    anterior = {"mrr": 0.83, "recall@1": 0.90, "recusa_correta": 0.995, "fidelidade": 0.9}
    linhas = {c.metrica: c for c in compare(atual, anterior, cfg)}
    assert linhas["mrr"].regrediu and linhas["mrr"].delta == pytest.approx(-0.03)
    assert not linhas["recall@1"].regrediu
    assert not linhas["recusa_correta"].regrediu
    assert linhas["fidelidade"].regrediu
    assert not any(c.regrediu for c in compare(atual, None, cfg))


def test_config_baseline_and_report(tmp_path: Path) -> None:
    assert load_config(tmp_path / "nada.toml") == ConfigAvaliacao()
    toml = tmp_path / "c.toml"
    toml.write_text(
        'max_queda = 0.05\nvigiadas = ["mrr", "recall@1"]\n[tolerancias]\n"recall@1" = 0.5\n',
        encoding="utf-8",
    )
    cfg = load_config(toml)
    assert cfg.max_queda == 0.05 and cfg.tolerancia("recall@1") == 0.5
    assert not any(c.regrediu for c in compare({"recall@1": 0.0}, {"recall@1": 0.4}, cfg))
    rel = evaluate(Stub(RESPOSTAS), ITENS, {"modelo": "hash"})
    base = tmp_path / "b.json"
    assert load_baseline(base) is None
    write_baseline(rel, base)
    assert load_baseline(base) == rel.metricas
    piorou = dict(rel.metricas, mrr=0.0)
    md = render_markdown(rel, compare(piorou, rel.metricas, cfg), cfg)
    assert "4 de 5 perguntas" in md and PENDENTE in md
    assert "FALHOU" in md and "| mrr |" in md
    assert "recusada no escopo" in md and "fora do escopo não recusada" in md
    assert "artigo esperado fora do top-10" not in md
    assert "mínima no escopo 0.800" in md
    ok = render_markdown(rel, compare(rel.metricas, rel.metricas, cfg), cfg)
    assert "**Resultado:** OK." in ok


def test_report_without_errors() -> None:
    itens = [ItemOuro(id="a", pergunta="qa", tipo="escopo", esperados=["lgpd:7"], revisao="ok")]
    rel = evaluate(Stub(RESPOSTAS), itens)
    md = render_markdown(rel, compare(rel.metricas, None, ConfigAvaliacao()), ConfigAvaliacao())
    assert "Nenhuma." in md and "Atenção" not in md


def test_cli_eval(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    @dataclass
    class FakeRetriever:
        embedder: FakeLLM = field(default_factory=FakeLLM)
        min_similarity: float = 0.85
        min_bm25: float = 1.0

    svc = Stub(RESPOSTAS)
    svc.retriever = FakeRetriever()  # type: ignore[attr-defined]
    monkeypatch.setattr(cli, "build_service", lambda: svc)
    gold = tmp_path / "o.jsonl"
    gold.write_text("\n".join(i.model_dump_json() for i in ITENS), encoding="utf-8")
    base = tmp_path / "b.json"
    revisao = tmp_path / "rev.csv"
    revisao.write_text("id,status\na,revisada\ng,descartada\n", encoding="utf-8")
    particao = tmp_path / "p.json"
    particao.write_text('{"calibracao": ["a", "f"], "relatorio": ["b", "c"]}', encoding="utf-8")
    args = [
        "eval",
        "--ouro",
        str(gold),
        "--saida",
        str(tmp_path / "r"),
        "--baseline",
        str(base),
        "--revisao",
        str(revisao),
        "--particao",
        str(particao),
    ]
    runner = CliRunner()
    r = runner.invoke(cli.app, [*args, "--atualizar-baseline"])
    assert r.exit_code == 0, r.output
    assert "Referência atualizada" in r.output and base.exists()
    assert (tmp_path / "r" / "ultimo.md").exists() and (tmp_path / "r" / "ultimo.json").exists()
    md = (tmp_path / "r" / "ultimo.md").read_text(encoding="utf-8")
    assert "2 de 4 perguntas avaliadas foram revisadas por humano" in md
    assert "1 descartadas" in md and "| Métrica | calibracao | relatorio |" in md
    assert "qg" not in md
    assert runner.invoke(cli.app, args).exit_code == 0
    csv_completo = tmp_path / "completo.csv"
    csv_completo.write_text("id,status\nzzz,revisada\n", encoding="utf-8")
    monkeypatch.setattr(cli, "REVISAO_CSV", csv_completo)
    sem_revisao = [
        str(tmp_path / "b2.json") if a == str(base) else a
        for a in args
        if a not in {"--revisao", str(revisao)}
    ]
    r = runner.invoke(cli.app, sem_revisao)
    assert r.exit_code == 0, r.output
    monkeypatch.setattr(cli, "OURO", gold)
    r = runner.invoke(cli.app, sem_revisao)
    assert r.exit_code != 0 and "zzz" in str(r.exception)
    data = json.loads(base.read_text(encoding="utf-8"))
    data["metricas"]["mrr"] = 1.0
    base.write_text(json.dumps(data), encoding="utf-8")
    r = runner.invoke(cli.app, args)
    assert r.exit_code == 1 and "REGREDIU" in r.output
    monkeypatch.delenv("LEGISRAG_LLM_PROVIDER", raising=False)
    monkeypatch.delenv("LEGISRAG_JUIZ_PROVIDER", raising=False)
    assert runner.invoke(cli.app, [*args, "--juiz"]).exit_code == 2
    monkeypatch.setenv("LEGISRAG_JUIZ_PROVIDER", "fake")
    r = runner.invoke(cli.app, [*args, "--juiz", "--atualizar-baseline"])
    assert r.exit_code == 0, r.output


def test_empty_subsets_are_omitted() -> None:
    rel = evaluate(Stub(RESPOSTAS), ITENS, subconjuntos={"calibracao": {"zzz"}})
    assert rel.metricas_subconjuntos == {}
    md = render_markdown(rel, compare(rel.metricas, None, ConfigAvaliacao()), ConfigAvaliacao())
    assert "Métricas por subconjunto" not in md
