# Handoff do LegisRAG

Estado do projeto ao fim do trabalho com o Devin e como continuar sem ele. O guia operacional
(comandos, atualização do corpus, CI) está em [docs/MANUTENCAO.md](docs/MANUTENCAO.md).

## O que está pronto

- **Corpus oficial:** LGPD, Marco Civil e CDC coletados do Planalto, com URL, data e SHA-256
  ([DATA_SOURCES.md](DATA_SOURCES.md)). São 626 trechos citáveis, divididos por artigo,
  parágrafo, inciso e alínea. Todo texto exibido é verificado literalmente contra o HTML coletado.
- **Busca híbrida** BM25 + vetorial (`multilingual-e5-small`, local) com fusão RRF, recusa por
  falta de evidência e reranker opcional, desligado.
- **Geração opcional com LLM** (OpenAI-compatível ou Anthropic, por variável de ambiente).
  A resposta só aparece com citações válidas e link do Planalto; sem chave, o sistema roda em
  modo somente recuperação.
- **Segurança:** o texto recuperado é tratado como dado, com testes de prompt injection e
  gitleaks no pre-commit e no CI ([docs/ameacas.md](docs/ameacas.md), [SECURITY.md](SECURITY.md)).
- **Comparação de versões** com a redação anterior transcrita do texto riscado do Planalto.
- **Avaliação:** conjunto de ouro (79 perguntas no escopo e 15 fora), recall@k, MRR e recusa,
  com relatório e trava de regressão no CI; LLM-juiz manual e desligado.
- **Revisão e calibração:** CSV de revisão humana, partição fixa calibração/relatório e
  varredura do limiar de recusa ([docs/calibracao-recusa.md](docs/calibracao-recusa.md)).
- **Interface** Gradio em pt-BR, API FastAPI, Docker e demo local com `make setup && make serve`.
  Não há hospedagem pública nem workflow de deploy
  ([ADR 0010](docs/adr/0010-sem-hospedagem-publica.md)).

## O que falta

1. **Revisar o conjunto de ouro** em [docs/revisao-conjunto-ouro.csv](docs/revisao-conjunto-ouro.csv),
   preenchendo a coluna `status`, e depois rodar `make revisao` e `make eval`. Hoje nenhuma
   pergunta foi revisada.
2. **Gravar o GIF da demo** e salvá-lo em `docs/img/demo.gif`. O espaço está marcado no README.
3. **Configurar a descrição e os topics do repositório** no GitHub (sugestão no PR de fechamento).

## Decisões pendentes (do autor)

- **Limiar de recusa e reranker.** A varredura em
  [docs/calibracao-recusa.md](docs/calibracao-recusa.md) recomenda uma configuração; o padrão
  (0,855, sem reranker) **não** foi alterado. Para adotar outra, mude `DEFAULT_MIN_SIMILARITY`
  em `src/legisrag/retrieval.py` (ou `LEGISRAG_RERANKER`) e atualize `eval/baseline.json` e o
  ADR 0006 no mesmo PR. O ideal é decidir depois da revisão, rodando `make calibrar` de novo.
- **LLM-juiz:** se quiser medir a fidelidade, cadastre a chave e ative o workflow manual
  ([eval/README.md](eval/README.md)).
- **E-mail nos commits:** parte do histórico usa o e-mail pessoal do autor como identidade de
  commit (ver "Segurança" abaixo). Reescrever o histórico é opcional e quebraria os links dos PRs.

## Segurança

Varredura feita no fechamento, em todas as branches e no histórico completo:

- gitleaks 8.30.0 no histórico (`gitleaks git --log-opts=--all`) e na árvore atual: nenhum
  segredo encontrado.
- Buscas por padrões de chave (OpenAI, Anthropic, Hugging Face, GitHub, AWS, Slack, chaves
  privadas), por arquivos `.env`, `.pem` e similares, e por CPF, CNPJ e telefone: nada encontrado.
- Único dado pessoal: o e-mail do autor nos metadados de 36 commits (somando todas as branches), que é o normal no git.
  Para evitar isso daqui em diante, use o e-mail `noreply` do GitHub em `git config user.email`.

## Como continuar sem o Devin

- Trabalhe por PR a partir da `main`, com Conventional Commits (o pre-commit valida) e o CI verde.
- Antes de abrir PR, rode `make check`; se mexer na busca, rode também `make eval`.
- Decisões novas vão em `docs/adr/` (modelo no [ADR 0001](docs/adr/0001-registrar-decisoes.md)).
- Mudanças na interface pedem um teste manual no navegador (`make serve`), com uma pergunta do
  escopo, uma fora do escopo e a aba "Comparar versões".
