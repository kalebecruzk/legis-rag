# 0009 — Interface Gradio montada na API e imagem Docker

## Contexto

A interface precisa ser em português do Brasil, testável no navegador e reproduzível
localmente sem chave de API. A API FastAPI já existe e o serviço de respostas carrega o modelo
de embeddings e o índice, o que leva alguns segundos.

## Decisão

- **Gradio montado no próprio app FastAPI** (`gr.mount_gradio_app`): interface em `/`, API em
  `/docs`. Um processo, uma porta e uma única instância do serviço para UI e API.
- **Formatação separada da interface** (`format_resposta`, `format_historico`), com testes
  unitários. Todo texto da lei e do usuário é escapado antes de virar Markdown.
- **`make serve` roda a ingestão e recria o índice se ele faltar ou estiver desatualizado**
  (`legisrag index --se-preciso`, que respeita `LEGISRAG_INDEX_DIR`), para que
  `make setup && make serve` funcione num clone novo e nunca sirva redações antigas. O CI
  testa essa primeira execução com embeddings por hashing, para não baixar o modelo.
- **Docker com o índice criado no build**: em execução, nada é baixado da internet e o Planalto
  não é acessado. Usuário sem privilégios, porta 8000, a mesma de `make serve`. O CI constrói a
  imagem e faz um smoke test, mas não publica imagem em registro nenhum.
- Sem chave de LLM, a interface roda em modo somente recuperação.

## Consequências

- A imagem é grande (~4,5 GB), por incluir modelo e índice.
- A interface depende do ciclo de versões do Gradio; o Dependabot acompanha.
- Alguns textos internos de acessibilidade do Gradio continuam em inglês.
- Hospedagem pública: ver [ADR 0010](0010-sem-hospedagem-publica.md).
