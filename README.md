# LegisRAG

Assistente de perguntas e respostas sobre a LGPD, o Marco Civil da Internet e o Código de
Defesa do Consumidor, que responde sempre citando o artigo exato do texto oficial e recusa
responder quando não encontra base legal.

> **Em construção.** Este README completo (demo, métricas e arquitetura) chega no último marco.

| Marco | Escopo | Status |
|---|---|---|
| 1 | Fundação e corpus estruturado | concluído |
| 2 | Indexação, busca híbrida e modo somente recuperação | em revisão |
| 3 | Geração com citações, segurança e comparação de versões | planejado |
| 4 | Avaliação automatizada | planejado |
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

`make ingest` gera `data/processed/<lei>.json` e `data/processed/chunks.jsonl` e falha se
algum texto extraído não existir literalmente na página oficial coletada.

- Fontes, datas de coleta e versões: [DATA_SOURCES.md](DATA_SOURCES.md)
- Decisões: [docs/adr/](docs/adr/)
- Segurança: [SECURITY.md](SECURITY.md) · Contribuição: [CONTRIBUTING.md](CONTRIBUTING.md)

*Informação educativa, não é parecer jurídico.*
