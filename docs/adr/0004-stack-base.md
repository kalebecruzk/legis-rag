# ADR 0004: Stack base do pipeline de dados

- Status: aceita
- Data: 2026-12-01

## Decisão

| Necessidade | Escolha | Motivo |
|---|---|---|
| Ambiente e lock | uv + Python 3.12 | instalação reprodutível e rápida (`uv.lock`) |
| Qualidade | ruff, mypy `strict`, pytest + pytest-cov | lint, tipos e cobertura mínima de 80% |
| HTTP | httpx | timeouts, redirecionamentos e `MockTransport` para testes sem rede |
| HTML | BeautifulSoup + lxml | tolera o HTML irregular do Planalto (tags abertas, Word) |
| Modelos | pydantic v2 | validação e serialização JSON do corpus |
| CLI | typer | comandos `collect`, `ingest` e `sources` |

Embeddings, banco vetorial e LLM ficam para os ADRs do marco 2 e 3.
