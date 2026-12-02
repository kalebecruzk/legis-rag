import unittest
from copy import deepcopy

from legis_rag.evaluation import compare, evaluate, render, score_case
from legis_rag.pipeline import Article


class EvaluationTest(unittest.TestCase):
    def setUp(self):
        self.article = Article("1/2001", "Lei de teste", ("Lei de Teste",), "3",
                               "https://example.com/", "O prazo para resposta é de vinte dias.")
        self.dataset = [
            {"id": "prazo", "pergunta": "Qual o prazo para resposta?",
             "artigos": [self.article.id], "evidencias": [["20 dias", "vinte dias"]]},
            {"id": "sem-evidencia", "pergunta": "Qual a duração da licença médica?",
             "artigos": [], "evidencias": []},
        ]
        self.report = evaluate([self.article], self.dataset)

    def test_scores_question_and_abstention(self):
        self.assertTrue(all(value == 1 for value in self.report["metricas"].values()))

    def test_flags_citation_that_does_not_support_the_answer(self):
        result = dict(self.report["casos"][0], resposta="O prazo é de noventa dias.")
        scores = score_case(self.dataset[0], result, {self.article.id: self.article})
        self.assertEqual(scores["grounding"], 0)
        self.assertEqual(scores["answer_coverage"], 0)

    def test_reports_metric_and_question_regressions(self):
        current = evaluate([], self.dataset)
        comparison = compare(current, self.report)
        self.assertIn("citation_f1", comparison[1])
        self.assertEqual([case["id"] for case, _ in comparison[2]], ["prazo"])
        markdown = render(current, self.report, comparison)
        self.assertIn("Bloqueante", markdown)
        self.assertIn("Qual o prazo para resposta?", markdown)
        self.assertNotIn(self.dataset[1]["pergunta"], markdown)

    def test_threshold_itself_is_not_blocking(self):
        current = deepcopy(self.report)
        current["metricas"]["recall_at_3"] = 0.98
        self.assertEqual(compare(current, self.report)[1], [])
        current["metricas"]["recall_at_3"] = 0.979
        self.assertEqual(compare(current, self.report)[1], ["recall_at_3"])

    def test_refuses_changed_questions(self):
        other = deepcopy(self.dataset)
        other[0]["pergunta"] = "O prazo é de quantos dias?"
        current = evaluate([self.article], other)
        with self.assertRaisesRegex(ValueError, "mesmo benchmark"):
            compare(current, self.report)
