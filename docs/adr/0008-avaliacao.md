# 0008 — Avaliação com conjunto de ouro e trava de regressão

- Status: aceito
- Data: 2026-12-01

## Contexto

O projeto precisa medir se encontra o artigo certo, se recusa perguntas fora do escopo e se
as respostas geradas são fiéis aos trechos citados. O CI normal roda sem chave de API.

## Decisão

- Conjunto de ouro em JSONL versionado (`eval/ouro.jsonl`), com artigos esperados no nível
  de artigo (`lei:artigo`). O nível de artigo é estável entre reindexações; parágrafos e
  incisos mudam de trecho com mais facilidade.
- Métricas de recuperação calculadas sobre artigos distintos, na ordem do primeiro trecho de
  cada artigo: recall@1/3/5/10 e MRR@10. Recusa medida pela própria regra de evidência do
  sistema (`Evidence.suficiente`).
- `eval/baseline.json` guarda as métricas aceitas e só muda por PR (`--atualizar-baseline`).
  O CI falha se uma métrica vigiada cair além da tolerância de `eval/config.toml`.
- Fidelidade medida por LLM-juiz que recebe só os trechos citados e a resposta, ambos
  escapados como dados; saída diferente de `SUSTENTADA`, ou erro do provedor, conta como falha.
  Roda apenas no workflow manual `avaliacao-juiz.yml`.

## Consequências

- O CI de avaliação depende do modelo real de embeddings (download com cache).
- Diferenças numéricas pequenas entre máquinas podem mudar uma pergunta perto do limiar;
  a tolerância de `recusa_correta` aceita a variação de uma pergunta.
- As métricas só valem tanto quanto o conjunto de ouro, que está pendente de revisão humana.
