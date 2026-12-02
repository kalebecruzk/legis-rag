# legis-rag

Assistente de linha de comando para consultar trechos de legislação brasileira com citação de artigos. Requer Python 3.10 ou superior. A execução é local, sem dependências, chaves ou chamadas a serviços externos.

```sh
python3 -m legis_rag 'Qual o prazo para desistir de um contrato feito por telefone?'
```

O pipeline lê um corpus em JSON, divide cada artigo em caput e parágrafos sem separar os incisos do seu enunciado, ranqueia os trechos com BM25 e extrai o trecho mais bem pontuado quando há sobreposição suficiente com a pergunta. O resultado traz a resposta literal, a norma, o número do artigo, a URL oficial e os IDs ranqueados. Quando a busca não encontra evidência suficiente, retorna `respondeu: false`.

O corpus inicial tem 21 artigos selecionados de textos atualizados da Câmara dos Deputados: [Código de Defesa do Consumidor](https://www2.camara.leg.br/legin/fed/lei/1990/lei-8078-11-setembro-1990-365086-normaatualizada-pl.html), [Lei de Acesso à Informação](https://www2.camara.leg.br/legin/fed/lei/2011/lei-12527-18-novembro-2011-611802-normaatualizada-pl.html) e [Lei Geral de Proteção de Dados Pessoais](https://www2.camara.leg.br/legin/fed/lei/2018/lei-13709-14-agosto-2018-787077-normaatualizada-pl.html). É um recorte estático, não uma base completa ou atualizada automaticamente. A resposta não combina artigos nem substitui a leitura da fonte oficial ou orientação jurídica.

Para usar outro recorte, passe `--corpus caminho.json`. O JSON contém uma lista de normas com `norma` (número/ano, sem separador de milhar), `titulo`, `apelidos`, `fonte` (URL HTTPS) e `artigos` (mapa de número de artigo para texto UTF-8). Use uma linha por caput, parágrafo, inciso ou alínea e conserve a ordem da fonte.

## Avaliação de qualidade

```sh
python3 -m unittest discover -s tests
python3 -m legis_rag.evaluation --baseline benchmark/baseline.json --markdown artifacts/comparison.md
```

O benchmark fixa 25 perguntas em português, incluindo 6 sem resposta no corpus. A referência inicial fica em [benchmark/baseline.json](benchmark/baseline.json). Cada execução grava `artifacts/eval.json` com as respostas, artigos recuperados e citados, escores por pergunta e hashes do corpus e do benchmark. Com `--baseline`, o Markdown inclui a tabela de deltas e todas as perguntas que pioraram, mesmo se a queda agregada for tolerada. O comando sai com código 1 se **qualquer** queda ultrapassar seu limite e com código 2 se a comparação for inválida, por exemplo, se o benchmark não for o mesmo.

| Métrica | O que mede | Queda tolerada |
| --- | --- | ---: |
| Recall@3 | Fração dos artigos esperados presentes nos três primeiros artigos distintos recuperados | 2 p.p. |
| F1 de citações | Equilíbrio entre precisão e revocação dos artigos citados nas perguntas respondíveis | 2 p.p. |
| Cobertura de evidências | Fração dos grupos de frases esperadas encontrados no trecho retornado | 2 p.p. |
| Fidelidade ao corpus | Respostas literais do artigo citado, ou abstenções sem citação | 0 p.p. |
| Abstenção fora do corpus | Fração de abstenções nas perguntas sem evidência | 0 p.p. |

As frases esperadas são um indicador de cobertura, não um parecer de correção jurídica. A linha de base já registra duas limitações: o trecho escolhido para os graus de sigilo não inclui os prazos, e a pergunta sem suporte sobre os contatos da autoridade de dados recebe um trecho relacionado, mas sem os contatos.

### Comparar um PR com a base

Em cada PR, o GitHub Actions avalia o candidato contra o commit-base do PR com o benchmark, o avaliador e os limites desse commit. Se a base ainda não tiver o avaliador, usa a referência inicial versionada no candidato. O resumo da execução tem o Markdown; o artefato `legis-rag-eval` guarda o resultado do candidato, a comparação e, quando aplicável, a execução da base. As execuções de `main` também guardam o resultado.

Para reproduzir localmente a comparação com uma base que já tem o avaliador, substitua `<sha-da-base>` pelo commit-base do PR e execute a partir do candidato:

```sh
git worktree add --detach ../legis-rag-base <sha-da-base>
PYTHONPATH=../legis-rag-base python3 ../legis-rag-base/legis_rag/evaluation.py --output artifacts/base.json
PYTHONPATH="$PWD" python3 ../legis-rag-base/legis_rag/evaluation.py \
  --corpus "$PWD/data/legislacao.json" --baseline artifacts/base.json --markdown artifacts/comparison.md
```

Para PRs que mexem na coleta, divisão, busca ou geração, publique a tabela e as perguntas que pioraram no PR; sinalize como bloqueante se o resultado ultrapassar algum limite. O workflow não publica comentários nem faz merge.
