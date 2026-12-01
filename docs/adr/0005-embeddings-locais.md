# ADR 0005: Embeddings locais com multilingual-e5-small via fastembed (ONNX)

- Status: aceita
- Data: 2026-12-01

## Contexto

O projeto precisa funcionar sem chave de API, em CPU, no CI e num Space gratuito do
Hugging Face. O texto é português jurídico.

## Decisão

- Modelo padrão: `intfloat/multilingual-e5-small` (384 dimensões, licença MIT), com os
  prefixos `query:` e `passage:` exigidos pela família E5.
- Execução com `fastembed` (ONNX Runtime) em vez de `sentence-transformers`: evita instalar
  PyTorch (centenas de MB a mais na imagem Docker) e roda bem em CPU. O modelo não está na
  lista nativa do fastembed, então é registrado como modelo customizado apontando para o
  `onnx/model.onnx` publicado pelo próprio autor no Hugging Face.
- O modelo é baixado na primeira execução para `data/models/` (`LEGISRAG_MODEL_CACHE`).
- Testes unitários usam `HashEmbedder` (saco de radicais com hashing): determinístico, sem
  rede. Os critérios de aceite com o modelo real rodam no job "Busca" do CI.

## Alternativas medidas (10 perguntas de calibração, só busca vetorial)

| Modelo | recall@5 | MRR | Tempo para indexar 626 trechos (CPU) |
|---|---|---|---|
| multilingual-e5-small | 0,80 | 0,68 | ~60 s |
| paraphrase-multilingual-MiniLM-L12-v2 | 0,80 | 0,61 | ~30 s |

`multilingual-e5-large` e `bge-m3` (mais de 2 GB) ficaram de fora pelo custo em CPU e no Space.

## Consequências

- Troca de modelo por `LEGISRAG_EMBEDDING_MODEL`; o índice guarda o nome do modelo e a busca
  recusa um índice criado com outro modelo.
