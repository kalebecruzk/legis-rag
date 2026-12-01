# Como contribuir

## Ambiente

```bash
make setup      # uv sync + hooks de pre-commit (inclui commit-msg)
make check      # lint, mypy strict, testes com cobertura, corpus contra a fonte
```

Requer [uv](https://docs.astral.sh/uv/) e Python 3.12 (o uv instala sozinho).

## Regras

- **Commits** no padrão [Conventional Commits](https://www.conventionalcommits.org/pt-br/)
  (`feat:`, `fix:`, `docs:`, `test:`, `ci:`, `build:`, `refactor:`, `chore:`). O hook
  `commit-msg` rejeita mensagens fora do padrão.
- **Um PR por mudança coerente**, sempre a partir da `main` atualizada. Nenhum workflow
  faz commit direto na `main`.
- **Testes** rodam sem rede e sem chave de API (`make test`), com LLM falso e embeddings de
  hashing. Cobertura mínima de 80% fora da camada de interface. A única exceção são os
  critérios de aceite com o modelo real de embeddings (`pytest -m network`), que baixam o
  modelo na primeira execução e rodam num job separado do CI, com cache.
- **Nunca escreva texto de lei à mão.** Todo texto jurídico vem do HTML oficial coletado.
  Para atualizar o corpus:
  1. `make collect` (baixa do Planalto e regenera `DATA_SOURCES.md`);
  2. revise o diff de `data/raw/manifest.json` e rode `make check`;
  3. abra um PR `feat(corpus): ...` explicando o que mudou na fonte.
- **Avaliação:** `make eval` compara as métricas com `eval/baseline.json` e falha se uma
  métrica vigiada cair além da tolerância de `eval/config.toml`. Para aceitar uma mudança
  de métricas, rode `uv run legisrag eval --atualizar-baseline` e explique a variação no PR.
  O job de avaliação do CI também usa o modelo real, com cache.
- Decisões de arquitetura relevantes viram ADR em `docs/adr/`.
