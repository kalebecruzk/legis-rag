# Calibração do limiar de recusa

Gerado por `make calibrar`. A varredura usa **só o subconjunto de calibração**; o subconjunto de relatório fica de fora para medir a configuração escolhida sem viés.

- Modelo de embeddings: `intfloat/multilingual-e5-small`
- Reranker testado: `BAAI/bge-reranker-v2-m3-int8`
- Partição: `eval/particao.json`, semente 20261201
- Calibração: 48 perguntas (40 no escopo, 8 fora do escopo)
- Relatório (não usado na varredura): 46 perguntas (39 no escopo, 7 fora do escopo)
- Mínimo de BM25 (fixo): 1.0

## Como ler

- **Limiar**: similaridade mínima (cosseno) do melhor trecho para responder. O padrão atual é 0.855; o mínimo de BM25 fica fixo no padrão.
- **Recusa correta**: fração das perguntas fora do escopo que o sistema recusa (maior é melhor). **Recusa indevida**: fração das perguntas do escopo recusadas (menor é melhor).
- **recall@k** e **MRR**: qualidade da ordenação, independente da recusa. **recall@5 efetivo** conta como erro a pergunta do escopo recusada.
- O reranker só reordena os trechos; a decisão de recusar usa as pontuações da busca híbrida. Por isso as colunas de recusa são iguais com e sem reranker.

## Varredura (subconjunto de calibração)

| Limiar | Reranker | Recusa correta | Recusa indevida | recall@1 | recall@5 | recall@5 efetivo | MRR |
|---|---|---|---|---|---|---|---|
| 0.800 | sem reranker | 0,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.805 | sem reranker | 0,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.810 | sem reranker | 0,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.815 | sem reranker | 0,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.820 | sem reranker | 0,125 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.825 | sem reranker | 0,500 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.830 | sem reranker | 0,750 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.835 | sem reranker | 0,875 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.840 | sem reranker | 1,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.845 **←** | sem reranker | 1,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.850 | sem reranker | 1,000 | 0,000 | 0,762 | 0,925 | 0,925 | 0,847 |
| 0.855 | sem reranker | 1,000 | 0,025 | 0,762 | 0,925 | 0,900 | 0,847 |
| 0.860 | sem reranker | 1,000 | 0,025 | 0,762 | 0,925 | 0,900 | 0,847 |
| 0.865 | sem reranker | 1,000 | 0,050 | 0,762 | 0,925 | 0,875 | 0,847 |
| 0.870 | sem reranker | 1,000 | 0,150 | 0,762 | 0,925 | 0,800 | 0,847 |
| 0.875 | sem reranker | 1,000 | 0,200 | 0,762 | 0,925 | 0,750 | 0,847 |
| 0.880 | sem reranker | 1,000 | 0,350 | 0,762 | 0,925 | 0,600 | 0,847 |
| 0.800 | BAAI/bge-reranker-v2-m3-int8 | 0,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.805 | BAAI/bge-reranker-v2-m3-int8 | 0,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.810 | BAAI/bge-reranker-v2-m3-int8 | 0,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.815 | BAAI/bge-reranker-v2-m3-int8 | 0,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.820 | BAAI/bge-reranker-v2-m3-int8 | 0,125 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.825 | BAAI/bge-reranker-v2-m3-int8 | 0,500 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.830 | BAAI/bge-reranker-v2-m3-int8 | 0,750 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.835 | BAAI/bge-reranker-v2-m3-int8 | 0,875 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.840 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.845 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.850 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,000 | 0,838 | 0,950 | 0,950 | 0,900 |
| 0.855 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,025 | 0,838 | 0,950 | 0,925 | 0,900 |
| 0.860 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,025 | 0,838 | 0,950 | 0,925 | 0,900 |
| 0.865 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,050 | 0,838 | 0,950 | 0,900 | 0,900 |
| 0.870 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,150 | 0,838 | 0,950 | 0,800 | 0,900 |
| 0.875 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,200 | 0,838 | 0,950 | 0,750 | 0,900 |
| 0.880 | BAAI/bge-reranker-v2-m3-int8 | 1,000 | 0,350 | 0,838 | 0,950 | 0,600 | 0,900 |

## Recomendação (a decisão é do autor; o padrão não foi alterado)

**Limiar 0.845, sem reranker.** É a configuração com o maior saldo entre recusa correta e recusa indevida (1,000 − 0,000 = 1,000). Os limiares de 0.840 a 0.850 empatam; escolhemos o centro da faixa, que deixa a mesma margem para perguntas novas dos dois lados.

**Reranker (`BAAI/bge-reranker-v2-m3-int8`):** no mesmo limiar, melhora a ordenação (recall@1 0,762 → 0,838, MRR 0,847 → 0,900, recall@5 0,925 → 0,950), mas não muda a recusa.

Tempo médio por pergunta nesta máquina (CPU, sem GPU): sem reranker: 0.05 s; BAAI/bge-reranker-v2-m3-int8: 23.31 s.

Cautela: o subconjunto de calibração é pequeno. Com poucas perguntas fora do escopo, cada uma muda a recusa correta em um degrau grande; refaça a varredura (`make calibrar`) depois da revisão humana do conjunto de ouro.

Configuração atual (0.855, sem reranker) no mesmo subconjunto: recusa correta 1,000, recusa indevida 0,025, recall@5 efetivo 0,900.

## Conferência no subconjunto de relatório

As mesmas métricas no subconjunto que a varredura não viu, para a configuração atual e a recomendada:

| Limiar | Reranker | Recusa correta | Recusa indevida | recall@1 | recall@5 | recall@5 efetivo | MRR |
|---|---|---|---|---|---|---|---|
| 0.855 | sem reranker | 0,857 | 0,000 | 0,744 | 0,923 | 0,923 | 0,829 |
| 0.845 | sem reranker | 0,857 | 0,000 | 0,744 | 0,923 | 0,923 | 0,829 |
