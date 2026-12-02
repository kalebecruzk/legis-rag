import argparse
import hashlib
import html
import json
import math
import re
from pathlib import Path
from statistics import mean

from legis_rag.pipeline import DEFAULT_CORPUS, Pipeline, collect, normalize


DEFAULT_DATASET = Path(__file__).resolve().parents[1] / "benchmark" / "perguntas.json"
PROTOCOL = 1
TOP_K = 3
# Tolerâncias absolutas na escala de 0 a 1.
METRICS = {
    "recall_at_3": ("Recall@3", 0.02),
    "citation_f1": ("F1 de citações", 0.02),
    "answer_coverage": ("Cobertura de evidências", 0.02),
    "grounding": ("Fidelidade ao corpus", 0.0),
    "abstention": ("Abstenção fora do corpus", 0.0),
}


def digest(data):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def phrase(text):
    return " ".join(re.findall(r"[a-z0-9]+", normalize(text)))


def grounded(result, sources):
    citations = result["citacoes"]
    if not result["respondeu"]:
        return int(not citations)
    return int(len(citations) == 1 and bool(result["resposta"].strip()) and all(
        (article := sources.get(citation["id"])) is not None
        and citation == article.citation()
        and result["resposta"] in article.text
        for citation in citations
    ))


def score_case(case, result, sources):
    expected = set(case["artigos"])
    scores = {"grounding": grounded(result, sources)}
    if not expected:
        return {**scores, "abstention": int(not result["respondeu"])}

    retrieved = set(result["recuperados"][:TOP_K])
    cited = {citation["id"] for citation in result["citacoes"]} if result["respondeu"] else set()
    answer = f" {phrase(result['resposta'])} " if result["respondeu"] else ""
    evidence = [any(f" {phrase(option)} " in answer for option in group)
                for group in case["evidencias"]]
    return {
        **scores,
        "recall_at_3": len(expected & retrieved) / len(expected),
        "citation_f1": 2 * len(expected & cited) / (len(expected) + len(cited)),
        "answer_coverage": mean(evidence),
    }


def validate_dataset(dataset):
    ids = set()
    if not isinstance(dataset, list) or not dataset:
        raise ValueError("O benchmark deve conter uma lista não vazia.")
    for case in dataset:
        if not isinstance(case, dict):
            raise ValueError("Cada pergunta deve ser um objeto.")
        case_id, question = case.get("id"), case.get("pergunta")
        references, groups = case.get("artigos"), case.get("evidencias")
        if not isinstance(case_id, str) or not case_id.strip() or case_id in ids:
            raise ValueError("IDs das perguntas devem ser únicos e não vazios.")
        if not isinstance(question, str) or not question.strip():
            raise ValueError(f"Pergunta vazia: {case_id}")
        if (not isinstance(references, list) or not all(
                isinstance(ref, str) and re.fullmatch(r"[1-9]\d*/\d{4}:art[1-9]\d*(?:-[A-Z])?", ref)
                for ref in references)):
            raise ValueError(f"IDs de artigos inválidos: {case_id}")
        if (not isinstance(groups, list) or bool(references) != bool(groups)
                or not all(isinstance(group, list) and group and all(
                    isinstance(option, str) and phrase(option) for option in group
                ) for group in groups)):
            raise ValueError(f"Grupos de evidências inválidos: {case_id}")
        ids.add(case_id)
    if len({bool(case["artigos"]) for case in dataset}) != 2:
        raise ValueError("Inclua perguntas com e sem evidência no corpus.")


def evaluate(articles, dataset):
    validate_dataset(dataset)
    pipeline = Pipeline(articles)
    sources = {article.id: article for article in articles}
    cases = []
    for case in dataset:
        result = pipeline.answer(case["pergunta"], top_k=TOP_K)
        cases.append({**case, **result, "metricas": score_case(case, result, sources)})
    return {
        "protocolo": PROTOCOL,
        "benchmark_sha256": digest(dataset),
        "corpus_sha256": digest([
            {**article.citation(), "norma_id": article.law,
             "apelidos": article.aliases, "texto": article.text}
            for article in articles
        ]),
        "casos": cases,
        "metricas": {name: mean(case["metricas"][name] for case in cases if name in case["metricas"])
                     for name in METRICS},
    }


def compare(current, baseline):
    if any(current[key] != baseline.get(key) for key in ("protocolo", "benchmark_sha256")):
        raise ValueError("Use o mesmo protocolo e o mesmo benchmark na referência e no candidato.")
    previous = {case["id"]: case["metricas"] for case in baseline["casos"]}
    if len(previous) != len(baseline["casos"]) or set(previous) != {c["id"] for c in current["casos"]}:
        raise ValueError("A linha de base não contém exatamente os casos do benchmark.")
    for metrics in [baseline["metricas"], *previous.values()]:
        if any(type(value) not in (int, float) or not math.isfinite(value)
               or not 0 <= value <= 1 for value in metrics.values()):
            raise ValueError("Métrica inválida na linha de base.")

    deltas = {name: current["metricas"][name] - baseline["metricas"][name] for name in METRICS}
    blockers = [name for name, (_, tolerance) in METRICS.items()
                if deltas[name] < -tolerance - 1e-12]
    worse = [
        (case, [name for name, value in case["metricas"].items()
                if value < previous[case["id"]][name] - 1e-12])
        for case in current["casos"]
    ]
    return deltas, blockers, [(case, drops) for case, drops in worse if drops]


def render(current, baseline=None, comparison=None):
    lines = [f"## Avaliação legis-rag · {len(current['casos'])} perguntas", ""]
    if baseline is None:
        lines += ["| Métrica | Resultado |", "| --- | ---: |"]
        lines.extend(f"| {label} | {current['metricas'][name]:.2%} |"
                     for name, (label, _) in METRICS.items())
        return "\n".join(lines) + "\n"

    deltas, blockers, worse = comparison
    verdict = "**Bloqueante** — queda além do limite." if blockers else "**Sem queda além dos limites.**"
    lines += [
        verdict, "",
        "| Métrica | Referência | Candidato | Variação | Queda tolerada |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, (label, tolerance) in METRICS.items():
        mark = " **(bloqueante)**" if name in blockers else ""
        delta = f"{deltas[name] * 100:+.2f}" if deltas[name] else "0.00"
        lines.append(f"| {label}{mark} | {baseline['metricas'][name]:.2%} "
                     f"| {current['metricas'][name]:.2%} | {delta} p.p. | {tolerance * 100:g} p.p. |")
    lines += ["", "### Perguntas que pioraram", ""]
    if not worse:
        lines.append("Nenhuma.")
    for case, drops in worse:
        question = html.escape(" ".join(case["pergunta"].split()))
        question = re.sub(r"([\\`*_{}\[\]])", r"\\\1", question)
        labels = ", ".join(METRICS[name][0] for name in drops)
        lines.append(f"- {question} — {labels}.")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Avalia respostas, citações, busca e abstenção.")
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--output", type=Path, default=Path("artifacts/eval.json"))
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--markdown", type=Path)
    args = parser.parse_args()
    try:
        dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
        current = evaluate(collect(args.corpus), dataset)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        baseline = json.loads(args.baseline.read_text(encoding="utf-8")) if args.baseline else None
        comparison = compare(current, baseline) if args.baseline else None
        report = render(current, baseline, comparison)
        if args.markdown:
            args.markdown.parent.mkdir(parents=True, exist_ok=True)
            args.markdown.write_text(report, encoding="utf-8")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))
    print(report, end="")
    return int(bool(comparison and comparison[1]))


if __name__ == "__main__":
    raise SystemExit(main())
