# Manutenção do LegisRAG

Guia para quem mantém o projeto sem ajuda do Devin. Todos os comandos rodam a partir da raiz
do repositório e nenhum precisa de chave de API.

## 1. Rodar o projeto

Pré-requisitos: `git`, `make` e [uv](https://docs.astral.sh/uv/). O uv instala o Python 3.12.

```bash
make setup    # dependências de uv.lock e hooks de pre-commit
make serve    # ingestão + índice se faltar ou estiver desatualizado; interface em http://127.0.0.1:8000
```

| Comando | O que faz |
|---|---|
| `make ask Q="..."` | Pergunta pela linha de comando. |
| `make check` | Ruff, mypy strict e testes com cobertura: o mesmo que o job principal do CI. |
| `make docker-build && make docker-run` | Imagem com índice pronto, em http://127.0.0.1:8000. |
| `make help` | Lista todos os alvos. |

Variáveis de ambiente (opcionais, num `.env` que **não** vai para o git): `LEGISRAG_LLM_PROVIDER`,
`LEGISRAG_LLM_MODEL` e `LEGISRAG_LLM_API_KEY` ligam a geração com LLM. `LEGISRAG_MIN_SIMILARITY`,
`LEGISRAG_MIN_BM25` e `LEGISRAG_RERANKER` ajustam a recusa e a reordenação. `LEGISRAG_INDEX_DIR`,
`LEGISRAG_DATA_DIR` e `LEGISRAG_MODEL_CACHE` mudam as pastas.

## 2. Atualizar o corpus

O HTML oficial fica versionado em `data/raw/`, com URL, data de coleta e SHA-256 no manifesto
([ADR 0002](adr/0002-snapshots-versionados-do-planalto.md)). O CI nunca acessa o Planalto.

```bash
git checkout -b chore/corpus-AAAA-MM-DD
make collect    # baixa de novo as três leis (rede) e regenera DATA_SOURCES.md
make ingest     # limpa, divide e verifica cada texto contra o HTML coletado
make check
make index && make eval
```

Abra um PR com `data/raw/`, o manifesto e `DATA_SOURCES.md`. Nunca edite texto de lei à mão:
todo texto exibido precisa existir literalmente no HTML coletado, e um teste falha se não existir.

O Planalto derruba conexões sem User-Agent de navegador; o coletor já envia um. Se a coleta
falhar com reset de conexão, tente de novo mais tarde, sem mudar o código.

## 3. O que fazer se uma lei mudar no Planalto

1. Rode a atualização acima. `git diff data/raw` e `DATA_SOURCES.md` mostram o que mudou,
   incluindo a nova norma alteradora.
2. Se `make ingest` ou os testes falharem, veja qual:
   - **Contagem de artigos** (`tests/test_real_corpus.py`, `BASE_ARTICLES` e `VETADOS`):
     confira na página oficial se um artigo foi incluído, revogado ou vetado e ajuste o teste.
   - **Verificação literal contra a fonte**: o parser leu errado um HTML novo. Corrija o parser
     em `src/legisrag/parse.py` com um teste de regressão; não altere o texto.
   - **Artigos esperados do conjunto de ouro** inexistentes: um artigo citado em
     `eval/ouro.jsonl` foi revogado. Atualize a pergunta e rode `make revisao`.
3. Rode `make eval`. Se as métricas mudarem por causa da nova redação, explique no PR e
   atualize a referência com `uv run legisrag eval --atualizar-baseline`.
4. A comparação de versões usa o texto riscado que o Planalto mantém. Uma redação nova vira
   "redação anterior" automaticamente se o Planalto riscar a antiga.

## 4. Rodar e atualizar a avaliação

```bash
make index      # se ainda não houver índice
make eval       # relatório em eval/relatorios/ultimo.md; falha se cair além de eval/config.toml
make revisao    # depois de revisar docs/revisao-conjunto-ouro.csv
make calibrar   # varredura do limiar (baixa o reranker, ~0,6 GB, na 1ª vez)
```

- A revisão humana do conjunto de ouro e a partição estão descritas em
  [eval/README.md](../eval/README.md).
- A referência `eval/baseline.json` só muda por PR, com `--atualizar-baseline` e justificativa.
- Para mudar o limiar de recusa, leia [calibracao-recusa.md](calibracao-recusa.md), altere
  `DEFAULT_MIN_SIMILARITY` em `src/legisrag/retrieval.py` e atualize o baseline e o ADR 0006.
- O LLM-juiz (fidelidade) é manual e desligado por padrão: veja a seção do juiz em
  [eval/README.md](../eval/README.md).

## 5. Depurar falhas de CI

O workflow [ci.yml](../.github/workflows/ci.yml) roda em cada PR, sem chave:

| Job | Falha comum | O que fazer |
|---|---|---|
| Lint, tipos e testes | Ruff, mypy ou cobertura abaixo de 80% | `make check` localmente; `uv run ruff format .` corrige formatação. |
| Lint, tipos e testes, passo "Demo local" | `make serve` não respondeu em `/health` | O log do servidor aparece no passo; reproduza com `LEGISRAG_EMBEDDING_MODEL=hash make serve`. |
| Corpus contra a fonte | Texto exibido não existe no HTML, ou `DATA_SOURCES.md` desatualizado | `make ingest` e `make sources`; veja a seção 3. |
| Busca híbrida (modelo real) | Pergunta de aceite fora do top-5 | `uv run pytest -m network -v` localmente (baixa o modelo). |
| Avaliação | Métrica caiu além da tolerância | Leia o relatório no resumo do job ou no artefato `relatorio-avaliacao`. Corrija a regressão ou justifique e atualize o baseline. |
| Varredura de segredos | O gitleaks encontrou algo parecido com chave | Remova o segredo, **revogue a chave** no provedor e, se já foi para o histórico, limpe o histórico. |
| Imagem Docker | `429 Too Many Requests` do Docker Hub | Problema temporário do Docker Hub: rode o job de novo. Localmente, use `docker build --build-arg BASE_IMAGE=mirror.gcr.io/library/python:3.12-slim -t legis-rag .`. |

- O cache do modelo de embeddings usa a chave `models-multilingual-e5-small-v1`. Mude a chave
  se trocar de modelo.
- O Dependabot abre PRs semanais. Faça merge só com o CI verde; atualizações do Gradio pedem
  um teste da interface no navegador.
