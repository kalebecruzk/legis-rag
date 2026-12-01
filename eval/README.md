# Avaliação

`make eval` (ou `uv run legisrag eval`) roda o conjunto de ouro contra o índice e grava
`eval/relatorios/ultimo.md` e `ultimo.json`. O comando compara as métricas com
[baseline.json](baseline.json) e sai com erro se uma métrica vigiada cair além da tolerância
definida em [config.toml](config.toml).

## Conjunto de ouro

[ouro.jsonl](ouro.jsonl) tem uma pergunta por linha:

```json
{"id": "q001", "pergunta": "...", "tipo": "escopo", "esperados": ["lgpd:5"], "revisao": "pendente de revisão humana"}
```

- `tipo`: `escopo` (precisa de `esperados`) ou `fora_do_escopo` (sem `esperados`; deve ser recusada).
- `esperados`: artigos no formato `lei:artigo` (`lgpd`, `mci`, `cdc`; ex.: `lgpd:55-J`). Um
  teste garante que cada artigo esperado existe no corpus vigente.
- `revisao`: todas as perguntas foram rascunhadas pelo Devin e estão como
  `pendente de revisão humana`. Ao revisar uma pergunta, troque o valor (ex.: `revisada por Kalebe`).
  O relatório mostra quantas perguntas ainda estão pendentes.

## Métricas

| Métrica | Definição |
|---|---|
| `recall@k` | Fração dos artigos esperados entre os k primeiros artigos distintos recuperados (média). |
| `mrr` | Média de 1/posição do primeiro artigo esperado (0 se não aparece no top-10). |
| `recusa_correta` | Fração das perguntas fora do escopo recusadas por falta de evidência. |
| `resposta_no_escopo` | Fração das perguntas do escopo que não foram recusadas. |
| `respostas_validas` | Com LLM configurado: fração das respostas geradas aprovadas pela validação de citações. |
| `fidelidade` | Com `--juiz`: fração das respostas aprovadas que o LLM-juiz considera sustentadas pelos trechos citados. |

## LLM-juiz (manual)

O workflow [Avaliação com LLM-juiz](../.github/workflows/avaliacao-juiz.yml) só roda por
`workflow_dispatch`, nunca em cron, e fica desativado até a variável de repositório
`LEGISRAG_JUIZ_ATIVO` valer `true`. Para ativar:

1. Cadastre a chave no secret `LEGISRAG_LLM_API_KEY` (e, se o juiz usar outro provedor,
   `LEGISRAG_JUIZ_API_KEY`).
2. Defina as variáveis `LEGISRAG_LLM_PROVIDER` e `LEGISRAG_LLM_MODEL` (opcionalmente
   `LEGISRAG_LLM_BASE_URL` e `LEGISRAG_JUIZ_PROVIDER`/`_MODEL`/`_BASE_URL`).
3. Defina `LEGISRAG_JUIZ_ATIVO=true` e rode o workflow em Actions.

Localmente: `LEGISRAG_LLM_PROVIDER=... uv run legisrag eval --juiz`.

## Limitações conhecidas

- As perguntas e os artigos esperados ainda não foram revisados por um humano.
- O limiar de recusa tem margem pequena: o relatório mostra a menor similaridade no escopo
  e a maior fora do escopo, que hoje se sobrepõem.
