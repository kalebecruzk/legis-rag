# LegisRAG

Assistente de perguntas e respostas sobre a LGPD, o Marco Civil da Internet e o Código de
Defesa do Consumidor, que responde sempre citando o artigo exato do texto oficial e recusa
responder quando não encontra base legal.

> **Em construção.** Este README completo (demo, métricas e arquitetura) chega no último marco.

| Marco | Escopo | Status |
|---|---|---|
| 1 | Fundação e corpus estruturado | concluído |
| 2 | Indexação, busca híbrida e modo somente recuperação | concluído |
| 3 | Geração com citações, segurança e comparação de versões | concluído |
| 4 | Avaliação automatizada | em revisão |
| 5 | Interface, publicação e README | planejado |

## Rodar sem chave de API

```bash
make setup    # requer uv
make ingest   # HTML oficial -> árvore de dispositivos -> trechos citáveis (sem rede)
make index    # LanceDB + BM25; baixa o modelo de embeddings (~470 MB) na 1ª vez
make ask Q="Posso desistir de uma compra feita pela internet?"
make serve    # API em http://127.0.0.1:8000/docs (POST /ask, GET /search)
make test
```

Sem chave de LLM, o sistema roda em **modo somente recuperação**: mostra os dispositivos
encontrados, com citação ("CDC, art. 49, caput") e link para a âncora no Planalto, e recusa
quando não encontra base legal.

## Com um LLM (opcional)

Copie `.env.example` para `.env` (fora do git) ou exporte as variáveis:

```bash
export LEGISRAG_LLM_PROVIDER=openai   # ou anthropic; "openai" cobre Groq, OpenRouter e Ollama
export LEGISRAG_LLM_MODEL=<modelo>
export LEGISRAG_LLM_API_KEY=<sua chave>
```

A resposta gerada só é exibida se cada frase citar um dos dispositivos recuperados (`[n]`),
sem links externos nem artigos fora dos trechos; caso contrário, o sistema recusa.
Detalhes em [docs/adr/0007](docs/adr/0007-llm-plugavel-e-defesas.md) e no
[modelo de ameaças](docs/ameacas.md).

## Comparação de versões

```bash
uv run legisrag versoes lgpd 5    # ou GET /versoes/lgpd/5 na API
```

Mostra os dispositivos alterados, a nota do Planalto ("Redação dada pela Lei nº …") e a
redação anterior, sempre transcrita do texto riscado da página oficial, com diff palavra a palavra.

## Avaliação

```bash
make eval    # recall@k, MRR e recusa; falha se cair além de eval/config.toml
```

Conjunto de ouro em [eval/ouro.jsonl](eval/ouro.jsonl): 79 perguntas no escopo, cada uma com
os artigos esperados, e 15 fora do escopo. **Todas estão marcadas como "pendente de revisão
humana"**: foram rascunhadas pelo Devin e ainda precisam ser revisadas por uma pessoa.

| Métrica (modo somente recuperação) | Valor |
|---|---|
| recall@1 | 0,753 |
| recall@5 | 0,924 |
| MRR | 0,838 |
| Recusa correta fora do escopo | 0,933 (14 de 15) |
| Perguntas do escopo respondidas | 0,987 (78 de 79) |

O CI publica o relatório completo no resumo do job e como artefato. A fidelidade das respostas
geradas é medida por um LLM-juiz num workflow manual (ver [eval/README.md](eval/README.md)).

`make ingest` gera `data/processed/<lei>.json` e `data/processed/chunks.jsonl` e falha se
algum texto extraído não existir literalmente na página oficial coletada.

- Fontes, datas de coleta e versões: [DATA_SOURCES.md](DATA_SOURCES.md)
- Decisões: [docs/adr/](docs/adr/)
- Segurança: [SECURITY.md](SECURITY.md) · Contribuição: [CONTRIBUTING.md](CONTRIBUTING.md)

*Informação educativa, não é parecer jurídico.*
