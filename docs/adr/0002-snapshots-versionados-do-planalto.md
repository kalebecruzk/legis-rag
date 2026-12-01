# ADR 0002: Versionar o HTML oficial do Planalto no repositório

- Status: aceita
- Data: 2026-12-01

## Contexto

- O texto das leis vem do portal do Planalto, que derruba conexões de clientes sem um
  User-Agent identificável e pode ficar fora do ar.
- O CI, a avaliação e a demo precisam ser reproduzíveis e não podem depender de rede.
- É preciso provar que todo texto exibido veio da fonte oficial.

## Decisão

- `legisrag collect` baixa as páginas com um User-Agent honesto
  (`LegisRAG/<versão>; +URL do repositório`), com novas tentativas, e grava o HTML **sem
  alterações** em `data/raw/<lei>.html`.
- `data/raw/manifest.json` guarda URL, data de coleta (UTC), sha256, tamanho e a versão do
  texto (norma alteradora mais recente citada nas notas do próprio Planalto).
- `.gitattributes` marca esses arquivos como binários, para o git não normalizar quebras de
  linha e quebrar o hash.
- O CI confere o sha256 e verifica que todo texto vigente e toda redação anterior extraídos
  existem literalmente no texto corrido da página (extraído por um caminho independente do
  parser estrutural).

## Consequências

- O repositório carrega cerca de 640 KB de HTML de domínio público (Lei nº 9.610/1998, art. 8º, IV).
- Atualizar o corpus é uma ação explícita (`make collect` + PR), com diff revisável.
