# ADR 0006: Busca híbrida (BM25 + vetorial), LanceDB e critério de recusa

- Status: aceita
- Data: 2026-12-01

## Decisão

- **Banco vetorial**: LanceDB embarcado (arquivos em `data/index/lancedb`, sem servidor),
  com distância cosseno. Cada linha guarda o vetor e o trecho completo em JSON.
- **BM25**: `bm25s`, com tokenização própria em português (minúsculas, sem acentos, sem
  stopwords, radical Snowball via PyStemmer). Números e algarismos romanos não passam pelo
  radicalizador, para que "art. 5º, XIX" continue buscável.
- **Fusão**: Reciprocal Rank Fusion (k = 60) sobre os 40 melhores de cada busca. RRF usa só a
  posição, então não depende de calibrar escalas diferentes entre BM25 e cosseno.
- **Reranking opcional**: cross-encoder do fastembed (`LEGISRAG_RERANKER`, ex.
  `BAAI/bge-reranker-v2-m3-int8`), desligado por padrão para manter a demo leve.
- **Recusa**: só há base legal quando (a) a maior similaridade cosseno é pelo menos
  `LEGISRAG_MIN_SIMILARITY` (padrão 0,855) **e** (b) o melhor escore BM25 é pelo menos
  `LEGISRAG_MIN_BM25` (padrão 1,0), ou seja, há termos relevantes em comum.

## Calibração do limiar (20 perguntas no escopo, 14 fora)

| Grupo | Menor similaridade | Maior similaridade |
|---|---|---|
| No escopo | 0,866 | 0,905 |
| Fora do escopo | 0,770 | 0,846 |

O BM25 sozinho não separa os grupos (perguntas fora do escopo também compartilham palavras
como "prazo" ou "valor"); por isso ele entra só como trava adicional. A margem entre os
grupos é pequena (cerca de 0,02): o limiar será reavaliado com o conjunto de ouro no marco 4,
que mede a taxa de recusa correta.

## Consequências

- Sem chave de API, a resposta é "somente recuperação": os dispositivos encontrados, com
  citação, link para a âncora oficial e o aviso "Informação educativa, não é parecer jurídico."
- O índice fica fora do git (`make index` recria em cerca de 1 minuto).
