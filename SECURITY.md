# Política de segurança

## Como reportar uma vulnerabilidade

Use o [reporte privado de vulnerabilidades do GitHub](https://github.com/kalebecruzk/legis-rag/security/advisories/new).
Não abra issue pública para falhas de segurança. Resposta inicial em até 7 dias.

## O que está no escopo

- Vazamento de segredos (chaves de provedores de LLM, tokens de deploy).
- Prompt injection que faça o sistema seguir instruções vindas do texto recuperado ou citar
  dispositivos que não estão no corpus.
- Adulteração do corpus: texto jurídico exibido que não exista na fonte oficial coletada.

## Práticas adotadas

Modelo de ameaças com mitigação e teste de cada item: [docs/ameacas.md](docs/ameacas.md).

- **Prompt injection**: trechos recuperados entram como dado delimitado e escapado; a resposta do
  LLM só é aceita com citações válidas, sem links externos e sem artigos fora dos trechos.
- **Segredos**: nunca no código nem no git. Chaves entram só por variável de ambiente ou
  secret do GitHub Actions. `gitleaks` roda no pre-commit e no CI (histórico completo).
- **Integridade do corpus**: o HTML oficial fica em `data/raw/` com sha256 no manifesto.
  O CI confere o hash e verifica que todo texto exibido (vigente ou redação anterior)
  existe literalmente na página coletada do Planalto.
- **Dados pessoais**: o corpus contém apenas textos legais de domínio público. O projeto
  não coleta nem armazena dados pessoais de usuários.
- **Dependências**: Dependabot semanal para Python (uv) e GitHub Actions.
