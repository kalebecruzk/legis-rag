# 0010 — Sem hospedagem pública: demo local reproduzível

## Contexto

O plano inicial previa publicar a interface em um serviço de hospedagem gratuito, com deploy
pelo GitHub Actions. A Definição de Pronto aceita, como alternativa, uma demo reproduzível
localmente.

## Decisão

A hospedagem pública foi **descartada por decisão do autor do projeto**. O repositório não tem
workflow de deploy, não publica imagens em registros e não depende de conta ou token em
serviço de hospedagem.

A demo é local e não precisa de chave:

- `make setup && make serve` → interface em http://127.0.0.1:8000 (API em `/docs`); ou
- `make docker-build && make docker-run` → a mesma interface, em http://127.0.0.1:8000.

O CI garante que a demo continua funcionando: constrói a imagem Docker e testa a interface,
`/health` e `/search` em cada PR.

## Consequências

- Quem avalia o projeto precisa rodá-lo localmente (uv ou Docker); o README mostra prints da
  interface funcionando para quem só quer ver o resultado.
- Nenhum segredo de deploy existe ou precisa ser gerenciado.
- Sem exposição pública, não há custo, abuso nem necessidade de rate limiting no projeto.
