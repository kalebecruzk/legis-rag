import json
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


DEFAULT_CORPUS = Path(__file__).resolve().parents[1] / "data" / "legislacao.json"
STOPWORDS = set("""
a ao aos as com como da das de dela delas dele desde do dos e em entre essa esse
esta este foi ha isso me meu minha na nas no nos o os ou para pela pelas pelo pelos
por posso pode podem quando qual quais que quem se sem ser seu sua tem ter uma um
sobre lhe sao voce lidam diz diga segundo artigo lei numero paragrafo caput
""".split())
LAW_NUMBER = re.compile(r"\blei\s+(?:n\s*[.º°o]*\s*)?(\d{1,3}(?:\.\d{3})+|\d+)\b")
ARTICLE_NUMBER = re.compile(r"\b(?:art\.?\s*|artigo\s+)(\d+(?:\s*-\s*[a-z])?)(?:o|°)?\b")
ARTICLE_ID = re.compile(r"[1-9]\d*(?:-[A-Z])?")
SUBITEM = re.compile(r"^(?:[IVXLCDM]+\s*[-–—]|[a-z]\))")
NO_ANSWER = "Não encontrei evidência suficiente no corpus para responder a esta pergunta."


def normalize(text):
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def terms(text):
    for word in re.findall(r"[a-z0-9]+", normalize(text)):
        if word in STOPWORDS or len(word) < 2 and not word.isdigit():
            continue
        if len(word) > 4:
            if word.endswith("oes"):
                word = word[:-3] + "ao"
            elif word.endswith("ais"):
                word = word[:-3] + "al"
            elif word.endswith("s"):
                word = word[:-1]
        yield word


@dataclass(frozen=True)
class Article:
    law: str
    title: str
    aliases: tuple[str, ...]
    number: str
    url: str
    text: str

    @property
    def id(self):
        return f"{self.law}:art{self.number}"

    def citation(self):
        return {
            "id": self.id,
            "norma": self.title,
            "artigo": self.number,
            "url": self.url,
        }


@dataclass(frozen=True)
class Chunk:
    article: Article
    text: str


def collect(path=DEFAULT_CORPUS):
    """Lê o corpus local em UTF-8 e preserva a fonte de cada artigo."""
    with Path(path).open(encoding="utf-8") as handle:
        source = json.load(handle)
    if not isinstance(source, list) or not source:
        raise ValueError("O corpus deve conter uma lista de normas não vazia.")

    articles = []
    seen = set()
    for law in source:
        if not isinstance(law, dict):
            raise ValueError("Cada norma deve ser um objeto.")
        number, title, url = (law.get(key) for key in ("norma", "titulo", "fonte"))
        aliases, entries = (law.get(key) for key in ("apelidos", "artigos"))
        if not isinstance(number, str) or not re.fullmatch(r"[1-9]\d*/\d{4}", number):
            raise ValueError("Use o formato numero/ano no identificador da norma.")
        if not isinstance(title, str) or not title.strip():
            raise ValueError(f"Título ausente: {number}")
        if not isinstance(url, str) or urlsplit(url).scheme != "https" or not urlsplit(url).hostname:
            raise ValueError(f"Fonte HTTPS inválida: {number}")
        if not isinstance(aliases, list) or not all(isinstance(s, str) and s.strip() for s in aliases):
            raise ValueError(f"Apelidos inválidos: {number}")
        if not isinstance(entries, dict) or not entries:
            raise ValueError(f"Artigos ausentes: {number}")
        for key, value in entries.items():
            if not ARTICLE_ID.fullmatch(key) or not isinstance(value, str) or not value.strip():
                raise ValueError(f"Artigo inválido: {number}:{key}")
            article = Article(number, title, tuple(aliases), key, url, value.strip())
            if article.id in seen:
                raise ValueError(f"Artigo duplicado: {article.id}")
            seen.add(article.id)
            articles.append(article)
    return articles


def chunk_article(article):
    """Divide por caput e parágrafos, mantendo os incisos com seu enunciado."""
    block = []
    for line in article.text.splitlines():
        line = line.strip()
        if not line:
            continue
        if not block or not SUBITEM.match(line):
            if block:
                yield Chunk(article, "\n".join(block))
            block = [line]
        else:
            block.append(line)
    if block:
        yield Chunk(article, "\n".join(block))


class Pipeline:
    def __init__(self, articles):
        self.articles = tuple(articles)
        self.chunks = tuple(chunk for article in self.articles for chunk in chunk_article(article))
        self.counts = tuple(Counter(terms(chunk.text)) for chunk in self.chunks)
        self.lengths = tuple(sum(count.values()) for count in self.counts)
        self.avg_length = sum(self.lengths) / len(self.lengths) if self.lengths else 1
        document_frequency = Counter(word for count in self.counts for word in count)
        self.idf = {
            word: math.log1p((len(self.counts) - freq + 0.5) / (freq + 0.5))
            for word, freq in document_frequency.items()
        }
        self.aliases = {
            (normalize(alias).strip(), article.law)
            for article in self.articles for alias in article.aliases
        }
        self.laws = {article.law for article in self.articles}

    def _query(self, question):
        query = normalize(question)
        scope = set()
        unknown_law = False
        for match in LAW_NUMBER.finditer(query):
            number = match[1].replace(".", "")
            year = re.match(r"\s*/\s*(\d{4})\b", query[match.end():])
            matches = {law for law in self.laws if law.split("/")[0] == number
                       and (year is None or law.endswith("/" + year[1]))}
            unknown_law |= not matches
            scope.update(matches)
        query = re.sub(LAW_NUMBER.pattern + r"(?:\s*/\s*\d{4}\b)?", " ", query)
        for alias, law in sorted(self.aliases, key=lambda item: (-len(item[0]), item)):
            query, matched = re.subn(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", " ", query)
            if matched:
                scope.add(law)
        refs = {
            re.sub(r"\s+", "", match[1]).upper() for match in ARTICLE_NUMBER.finditer(query)
        }
        query = ARTICLE_NUMBER.sub(" ", query)
        return frozenset(terms(query)), scope, refs, unknown_law

    def _rank(self, words, scope, refs):
        if not words and not (scope and refs):
            return []
        ranked = []
        for i, chunk in enumerate(self.chunks):
            article, count = chunk.article, self.counts[i]
            if (scope and article.law not in scope) or (refs and article.number not in refs):
                continue
            matched = words & count.keys()
            if words and not matched:
                continue
            norm = 1.2 * (0.25 + 0.75 * self.lengths[i] / (self.avg_length or 1))
            score = sum(
                self.idf[word] * count[word] * 2.2 / (count[word] + norm)
                for word in sorted(matched)
            )
            ranked.append((score, i, len(matched)))
        return sorted(ranked, key=lambda item: (-item[0], item[1]))

    def answer(self, question, top_k=3):
        if top_k < 1:
            raise ValueError("top_k deve ser positivo.")
        words, scope, refs, unknown_law = self._query(question)
        ranked = [] if unknown_law else self._rank(words, scope, refs)

        retrieved = list(dict.fromkeys(self.chunks[i].article.id for _, i, _ in ranked))[:top_k]
        if ranked:
            _, best, overlap = ranked[0]
            explicit_article = bool(scope and refs)
            sufficient = (explicit_article and not words) or (
                overlap >= min(2, len(words)) and overlap >= math.ceil(0.4 * len(words))
            )
            if sufficient:
                chunk = self.chunks[best]
                return {
                    "respondeu": True,
                    "resposta": chunk.text,
                    "citacoes": [chunk.article.citation()],
                    "recuperados": retrieved,
                }
        return {"respondeu": False, "resposta": NO_ANSWER, "citacoes": [], "recuperados": retrieved}
