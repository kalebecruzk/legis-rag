import json
import tempfile
import unittest
from pathlib import Path

from legis_rag.pipeline import Pipeline, chunk_article, collect


class PipelineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.articles = collect()
        cls.pipeline = Pipeline(cls.articles)

    def test_returns_exact_excerpt_and_official_citation(self):
        result = self.pipeline.answer("O que diz o artigo 49 da Lei nº 8.078/1990?")
        self.assertTrue(result["respondeu"])
        self.assertIn("no prazo de 7 dias", result["resposta"])
        self.assertEqual(result["recuperados"], ["8078/1990:art49"])
        article = next(a for a in self.articles if a.id == "8078/1990:art49")
        self.assertEqual(result["citacoes"], [article.citation()])
        self.assertIn(result["resposta"], article.text)

    def test_explicit_article_ordinal_and_law_alias(self):
        result = self.pipeline.answer("O que diz o art. 8º da LGPD?")
        self.assertEqual(result["citacoes"][0]["id"], "13709/2018:art8")

    def test_scope_keeps_laws_with_same_article_separate(self):
        cdc = self.pipeline.answer("O que diz o art. 18 do CDC?")
        lgpd = self.pipeline.answer("O que diz o art. 18 da LGPD?")
        self.assertEqual(cdc["recuperados"], ["8078/1990:art18"])
        self.assertEqual(lgpd["recuperados"], ["13709/2018:art18"])

    def test_abstains_without_evidence(self):
        questions = (
            "Qual a resistência elétrica do tungstênio?",
            "O que diz o art. 49 da Lei nº 8.078/2020?",
            "O que diz o art. 1º da LGPD?",
        )
        for question in questions:
            with self.subTest(question=question):
                result = self.pipeline.answer(question)
                self.assertFalse(result["respondeu"])
                self.assertFalse(result["citacoes"])

    def test_chunk_keeps_items_with_paragraph(self):
        article = next(a for a in self.articles if a.id == "12527/2011:art24")
        chunks = list(chunk_article(article))
        self.assertNotIn("25 (vinte e cinco) anos", chunks[0].text)
        self.assertTrue(chunks[1].text.startswith("§ 1º "))
        self.assertIn("III - reservada", chunks[1].text)
        self.assertTrue(all(chunk.article is article and chunk.text in article.text for chunk in chunks))

    def test_corpus_rejects_duplicate_articles(self):
        law = {"norma": "1/2001", "titulo": "Lei de teste",
               "fonte": "https://example.com/", "apelidos": [], "artigos": {"1": "Texto."}}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "corpus.json"
            path.write_text(json.dumps([law, law]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Artigo duplicado"):
                collect(path)
