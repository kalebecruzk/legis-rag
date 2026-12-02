# LegisRAG

[![CI](https://github.com/kalebecruzk/legis-rag/actions/workflows/ci.yml/badge.svg)](https://github.com/kalebecruzk/legis-rag/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/python-3.12-blue)
![mypy strict](https://img.shields.io/badge/mypy-strict-blue)
![cobertura ≥ 80%](https://img.shields.io/badge/cobertura-%E2%89%A580%25-brightgreen)
[![Licença MIT](https://img.shields.io/badge/licen%C3%A7a-MIT-green)](LICENSE)

**Pergunte sobre a LGPD, o Marco Civil da Internet ou o Código de Defesa do Consumidor.**
Cada resposta cita lei, artigo e dispositivo, com link para o trecho no texto oficial do Planalto.
Se não há base nos textos, o sistema recusa em vez de inventar. Roda sem chave de API.

*Informação educativa, não é parecer jurídico.*

## Demo

<!-- GIF DA DEMO (a gravar pelo autor): salve em docs/img/demo.gif e troque este comentário por
![Demo: pergunta respondida com citação e pergunta fora do escopo recusada](docs/img/demo.gif)
-->
> 🎬 **Espaço reservado para o GIF da demo** (pergunta com citação e pergunta fora do escopo
> recusada). Enquanto isso, veja os prints abaixo.

| Pergunta com citações | Recusa sem base legal |
|---|---|
| ![Resposta à pergunta "O que a LGPD considera dado pessoal sensível?" com o art. 5º, II em primeiro lugar](docs/img/pergunta.png) | ![Pergunta sobre receita de bolo recusada por falta de base legal](docs/img/recusa.png) |

**Comparação de versões:** redação atual, redação anterior (transcrita do texto riscado do
Planalto) e diferença palavra a palavra.

![Comparação de versões do art. 5º da LGPD](docs/img/versoes.png)

Não há hospedagem pública, por decisão do autor ([ADR 0010](docs/adr/0010-sem-hospedagem-publica.md)):
a demo roda na sua máquina em poucos minutos, sem chave de API, como descrito abaixo.

## Rodar em 5 minutos, sem chave de API

Pré-requisitos: `git`, `make` e [uv](https://docs.astral.sh/uv/getting-started/installation/)
(o uv instala o Python 3.12 sozinho). Nenhuma chave de API.

```bash
git clone https://github.com/kalebecruzk/legis-rag.git && cd legis-rag
make setup    # dependências travadas em uv.lock
make serve    # 1ª vez: gera os trechos do HTML oficial versionado, baixa o modelo (~470 MB) e indexa
```

Abra **http://127.0.0.1:8000**: interface em pt-BR, em modo somente recuperação. A API fica em
http://127.0.0.1:8000/docs. Nas próximas vezes, `make serve` sobe em segundos.

Ou com Docker, sem instalar Python (o índice é criado durante o build; nada é baixado em
tempo de execução):

```bash
make docker-build && make docker-run    # http://127.0.0.1:8000
```

Outros comandos: `make ask Q="Posso desistir de uma compra feita pela internet?"`,
`make eval`, `make test`, `make check` e `make help`.

Sem chave, o sistema roda em **modo somente recuperação**: mostra os dispositivos encontrados,
transcritos do texto oficial, com citação ("CDC, art. 49, caput") e link para a âncora no Planalto.

## Arquitetura

```mermaid
flowchart LR
    P[planalto.gov.br] -->|make collect<br/>manual| R[(data/raw<br/>HTML + SHA-256)]
    R -->|make ingest| A[Parser estrutural<br/>artigo, §, inciso, alínea<br/>+ redações riscadas]
    A -->|verificação literal<br/>contra o HTML| C[(626 trechos<br/>citáveis)]
    C -->|make index| B[(BM25<br/>bm25s)]
    C -->|e5-small local| V[(LanceDB<br/>vetores)]
    Q[Pergunta] --> H{Busca híbrida<br/>RRF}
    B --> H
    V --> H
    H -->|evidência<br/>insuficiente| X[Recusa:<br/>sem base legal]
    H -->|sem LLM| S[Somente recuperação:<br/>dispositivos + links]
    H -->|com LLM| G[Geração com<br/>citações n]
    G --> GV{Validação:<br/>citações, links,<br/>artigos}
    GV -->|inválida| X
    GV -->|válida| OK[Resposta citada]
    S --> UI[Gradio + FastAPI]
    OK --> UI
    X --> UI
```

## Avaliação

```bash
make eval    # recall@k, MRR e recusa; falha se cair além de eval/config.toml
```

### Status da avaliação

<!-- status-avaliacao:inicio (gerado por `make revisao`) -->
| Perguntas no conjunto de ouro | Revisadas por humano | Pendentes | Descartadas |
|---|---|---|---|
| 94 | 0 | 94 | 0 |
<!-- status-avaliacao:fim -->

O conjunto de ouro foi rascunhado pelo Devin e é revisado pelo autor em
[docs/revisao-conjunto-ouro.csv](docs/revisao-conjunto-ouro.csv) (coluna `status`: `revisada`
ou `descartada`). Perguntas descartadas saem da avaliação; o relatório mostra quantas já foram
revisadas. A calibração do limiar de recusa está em
[docs/calibracao-recusa.md](docs/calibracao-recusa.md), feita só no subconjunto de calibração.

Conjunto de ouro em [eval/ouro.jsonl](eval/ouro.jsonl): 79 perguntas no escopo, cada uma com
os artigos esperados, e 15 fora do escopo.

| Métrica (modo somente recuperação, `multilingual-e5-small`) | Valor |
|---|---|
| recall@1 | 0,753 |
| recall@5 | 0,924 |
| recall@10 | 0,949 |
| MRR | 0,838 |
| Recusa correta fora do escopo | 0,933 (14 de 15) |
| Perguntas do escopo respondidas | 0,987 (78 de 79) |

O CI roda a avaliação a cada PR, publica o relatório no resumo do job e falha se uma métrica
cair além do limite. A fidelidade das respostas geradas é medida por um LLM-juiz em um
workflow manual, desligado por padrão ([eval/README.md](eval/README.md)).

## Com um LLM (opcional)

Copie `.env.example` para `.env` (fora do git) ou exporte as variáveis:

```bash
export LEGISRAG_LLM_PROVIDER=openai   # ou anthropic; "openai" cobre Groq, OpenRouter e Ollama
export LEGISRAG_LLM_MODEL=<modelo>
export LEGISRAG_LLM_API_KEY=<sua chave>
```

A resposta gerada só é exibida se cada frase citar um dos dispositivos recuperados (`[n]`),
sem links externos nem artigos fora dos trechos; caso contrário, o sistema recusa.

## Decisões técnicas

| Decisão | Por quê | ADR |
|---|---|---|
| HTML oficial versionado no repo, com SHA-256 | O Planalto bloqueia clientes automatizados; CI e avaliação não dependem do site | [0002](docs/adr/0002-snapshots-versionados-do-planalto.md) |
| Divisão por dispositivo legal, não por tamanho | A citação precisa apontar artigo, parágrafo e inciso exatos | [0003](docs/adr/0003-divisao-estrutural-e-versoes.md) |
| Embeddings locais com fastembed (ONNX) | Sem chave e sem PyTorch na imagem | [0005](docs/adr/0005-embeddings-locais.md) |
| BM25 + vetorial com RRF e limiar duplo de evidência | Termos jurídicos exatos e paráfrases; recusa quando nenhum dos dois sustenta | [0006](docs/adr/0006-busca-hibrida-e-recusa.md) |
| LLM plugável, contexto tratado como dado, validação pós-geração | Defesa contra prompt injection e alucinação de citações | [0007](docs/adr/0007-llm-plugavel-e-defesas.md) |
| Baseline versionado e trava de regressão no CI | Mudanças na busca precisam justificar a métrica | [0008](docs/adr/0008-avaliacao.md) |
| Gradio montado no mesmo app FastAPI; Docker com índice pronto | Um processo, uma porta, mesmo serviço para UI e API | [0009](docs/adr/0009-interface-e-docker.md) |
| Sem hospedagem pública; demo local verificada no CI | Decisão do autor: sem conta, token ou workflow de deploy | [0010](docs/adr/0010-sem-hospedagem-publica.md) |

## Limitações

- **Conjunto de ouro pendente de revisão humana.** As perguntas e os artigos esperados foram
  rascunhados pelo Devin; as métricas acima valem para esse rascunho (andamento em
  "Status da avaliação").
- **O limiar de recusa não separa todos os casos.** A menor similaridade de uma pergunta do
  escopo (0,854) está abaixo da maior de uma pergunta fora do escopo (0,856): uma pergunta
  sobre multa de trânsito passa e uma sobre o art. 20 da LGPD é recusada. A varredura em
  [docs/calibracao-recusa.md](docs/calibracao-recusa.md) recomenda uma configuração, ainda não
  adotada.
- **Versões:** só as redações anteriores que o Planalto mantém riscadas na página. Não há
  reconstrução histórica completa nem consulta "como era a lei em tal data".
- **Corpus fixo:** três leis, na coleta registrada em [DATA_SOURCES.md](DATA_SOURCES.md).
  Atualizar exige `make collect` e um PR. Regulamentos da ANPD e jurisprudência ficam fora.
- **Imagem Docker grande (~4,5 GB)**, por incluir modelo e índice prontos.
- Sem demo pública: é preciso rodar localmente (uv ou Docker).

## Como foi construído

O projeto foi construído com o [Devin](https://devin.ai), um agente de engenharia de software,
em cinco PRs, um por marco:
[M1](https://github.com/kalebecruzk/legis-rag/pull/1) ·
[M2](https://github.com/kalebecruzk/legis-rag/pull/5) ·
[M3](https://github.com/kalebecruzk/legis-rag/pull/6) ·
[M4](https://github.com/kalebecruzk/legis-rag/pull/7) ·
[M5](https://github.com/kalebecruzk/legis-rag/pull/8), mais um PR final de acabamento.

**Feito pelo humano (Kalebe):** requisitos, critérios de qualidade e restrições (nunca inventar
texto de lei, recusar sem base, CI sem chave, juiz só manual); aprovação do plano e de cada
decisão de escopo, inclusive a de não hospedar publicamente; revisão e merge de cada PR.

**Automatizado pelo Devin:** coleta, parser, índice, busca, geração, defesas, testes, CI,
interface, documentação, o rascunho do conjunto de ouro e os testes da interface no navegador.
O revisor automático Devin Review apontou bugs reais ao longo dos PRs (por exemplo, o caput do
art. 57 do CDC perdido pelo parser e uma chave de API que podia vazar para outro provedor);
todos foram corrigidos com teste de regressão.

**Ainda não revisado por humano:** o conjunto de ouro de avaliação (revisão em andamento no
[CSV de revisão](docs/revisao-conjunto-ouro.csv)) e a escolha do limiar de recusa. Todo texto jurídico exibido vem da página oficial: o CI falha se algum trecho, inclusive
redação anterior, não existir literalmente no HTML coletado do Planalto.

## Mais

- Manutenção (corpus, avaliação, CI): [docs/MANUTENCAO.md](docs/MANUTENCAO.md) · Estado do
  projeto e próximos passos: [HANDOFF.md](HANDOFF.md)
- Fontes, datas de coleta e versões: [DATA_SOURCES.md](DATA_SOURCES.md)
- Modelo de ameaças: [docs/ameacas.md](docs/ameacas.md) · Segurança: [SECURITY.md](SECURITY.md)
- Contribuição: [CONTRIBUTING.md](CONTRIBUTING.md) · Licença: [MIT](LICENSE)

*Informação educativa, não é parecer jurídico.*
