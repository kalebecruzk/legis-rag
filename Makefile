.DEFAULT_GOAL := help
UV ?= uv

.PHONY: help setup collect ingest sources index ask eval serve docker-build docker-run test lint typecheck check

help: ## Lista os comandos
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "}; {printf "  make %-10s %s\n", $$1, $$2}'

setup: ## Instala dependências e hooks de pre-commit
	$(UV) sync --frozen
	$(UV) run pre-commit install

collect: ## Baixa de novo as leis do Planalto (rede) e atualiza o manifesto
	$(UV) run legisrag collect
	$(UV) run legisrag sources

ingest: ## Limpa e divide as leis versionadas em data/raw (sem rede)
	$(UV) run legisrag ingest

sources: ## Regenera DATA_SOURCES.md a partir do manifesto
	$(UV) run legisrag sources

index: ingest ## Cria o índice híbrido (roda a ingestão antes; baixa o modelo na 1ª vez)
	$(UV) run legisrag index

ask: ## Pergunta pela linha de comando: make ask Q="o que é dado sensível?"
	@test -n '$(subst ','\'',$(value Q))' || (echo 'Uso: make ask Q="sua pergunta"' && exit 1)
	$(UV) run legisrag ask '$(subst ','\'',$(value Q))'

eval: ## Avaliação (recall@k, MRR, recusa); falha se cair além de eval/config.toml
	$(UV) run legisrag eval

revisao: ## Regenera docs/revisao-conjunto-ouro.csv (mantém a coluna status), a partição e o status no README
	$(UV) run legisrag revisao

calibrar: ## Varre o limiar de recusa, com e sem reranker, no subconjunto de calibração (baixa o reranker)
	$(UV) run legisrag calibrar

serve: ## Interface em http://127.0.0.1:8000 e API em /docs (cria o índice se faltar)
	$(UV) run legisrag index --se-preciso
	$(UV) run legisrag serve

docker-build: ## Imagem Docker com o índice pronto
	docker build -t legis-rag .

docker-run: ## Sobe a imagem em http://127.0.0.1:8000
	docker run --rm -p 8000:8000 legis-rag

test: ## Testes com cobertura (sem rede, sem chave)
	$(UV) run pytest --cov --cov-report=term-missing

lint: ## Ruff (lint e formatação)
	$(UV) run ruff check .
	$(UV) run ruff format --check .

typecheck: ## mypy strict
	$(UV) run mypy

check: lint typecheck test ## Tudo que o CI roda
	$(UV) run legisrag ingest
	$(UV) run legisrag sources --check
