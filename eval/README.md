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
  `pendente de revisão humana`.

## Revisão humana

A revisão é feita em [docs/revisao-conjunto-ouro.csv](../docs/revisao-conjunto-ouro.csv), sem
editar `ouro.jsonl`. Cada linha traz a pergunta, o tipo, os artigos esperados (lei, artigo,
parágrafo; o rascunho espera sempre o artigo inteiro) e o link oficial do Planalto. Preencha a
coluna `status`:

| status | Efeito |
|---|---|
| vazio ou `pendente` | Avaliada; conta como pendente de revisão. |
| `revisada` | Avaliada; conta como revisada por humano. |
| `descartada` | Fica fora da avaliação e da calibração. |

Outro valor faz a avaliação falhar com erro, para não passar despercebido. `make revisao`
regenera o CSV (mantendo a coluna `status`), a partição e o quadro "Status da avaliação" do
README. Rode-o depois de revisar e de qualquer mudança em `ouro.jsonl`; um teste falha se
algum desses arquivos estiver desatualizado. Para corrigir uma pergunta ou os artigos
esperados, edite `ouro.jsonl` no mesmo PR.

O rascunho não tem perguntas do tipo "ambígua". Uma pergunta que você julgue ambígua pode ser
marcada como `descartada`, ou reescrita em `ouro.jsonl`.

## Partição calibração / relatório

[particao.json](particao.json) divide o conjunto em dois subconjuntos fixos, sem sobreposição:
metade de cada tipo para **calibração** e metade para **relatório**, sorteada com a semente
`20261201` (`legisrag.revisao.SEMENTE`). A partição inclui as perguntas descartadas, para não
mudar quando a revisão avança; elas só são filtradas na hora de avaliar.

- `make calibrar` varre o limiar de recusa, com e sem reranker, **só na calibração** e grava
  [docs/calibracao-recusa.md](../docs/calibracao-recusa.md).
- `make eval` mostra as métricas do conjunto inteiro e de cada subconjunto. Para escolher uma
  configuração sem viés, compare-as no subconjunto de relatório.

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

- As perguntas e os artigos esperados ainda não foram revisados por um humano (o quadro
  "Status da avaliação" do README mostra o andamento).
- O limiar de recusa tem margem pequena: o relatório mostra a menor similaridade no escopo
  e a maior fora do escopo, que hoje se sobrepõem.
