# 0009 — Interface Gradio e publicação no Hugging Face Spaces

## Contexto

A interface precisa ser em português do Brasil, testável no navegador e publicável sem servidor
próprio. A API FastAPI já existe e o serviço de respostas carrega o modelo de embeddings e o
índice, o que leva alguns segundos.

## Decisão

- **Gradio montado no próprio app FastAPI** (`gr.mount_gradio_app`): interface em `/`, API em
  `/docs`. Um processo, uma porta e uma única instância do serviço para UI e API.
- **Formatação separada da interface** (`format_resposta`, `format_historico`), com testes
  unitários. Todo texto da lei e do usuário é escapado antes de virar Markdown.
- **Docker com o índice criado no build**: em execução, nada é baixado da internet e o Planalto
  não é acessado. Usuário sem privilégios, porta 7860 (padrão do Spaces).
- **Hugging Face Spaces com SDK Docker**, publicado por `deploy-space.yml` só manualmente ou em
  tags `v*`. O workflow envia o código ao repositório do Space usando o secret `HF_TOKEN` e a
  variável `HF_SPACE_ID`, e nunca grava neste repositório. Sem `HF_SPACE_ID`, o job é pulado.
- A demo pública roda sem LLM, em modo somente recuperação, para não expor custo nem chave.

## Consequências

- A imagem é grande (~4,5 GB), por incluir modelo e índice.
- A interface depende do ciclo de versões do Gradio; o Dependabot acompanha.
- Alguns textos internos de acessibilidade do Gradio continuam em inglês.
