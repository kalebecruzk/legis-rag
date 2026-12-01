# ADR 0007: LLM plugável e defesas contra prompt injection

- Status: aceita
- Data: 2026-12-01

## Decisão

- **Interface mínima** `LLM.complete(system, user) -> str`, com implementações via `httpx`
  (sem SDKs): `openai` (qualquer API compatível: OpenAI, Groq, OpenRouter, Ollama),
  `anthropic` e `fake` (testes). Escolha por `LEGISRAG_LLM_PROVIDER`; modelo obrigatório em
  `LEGISRAG_LLM_MODEL`; chave em `LEGISRAG_LLM_API_KEY` (ou `OPENAI_API_KEY`/`ANTHROPIC_API_KEY`).
  Sem provedor, ou com configuração incompleta, o sistema roda em modo somente recuperação e
  informa o motivo em `diagnostico`.
- **Ordem de decisão**: evidência da busca insuficiente → recusa **sem chamar o LLM**; LLM
  indisponível → somente recuperação; resposta do LLM passa por `validate_answer`:
  1. `SEM_BASE_LEGAL` ou vazio → recusa;
  2. sem nenhuma citação `[n]`, ou com `[n]` fora dos trechos → descartada;
  3. link que não seja uma das URLs oficiais dos trechos → descartada;
  4. menção a "art. N" que não esteja entre os artigos recuperados (nem citados no texto deles)
     → descartada.
  Resposta descartada vira recusa (`status=sem_base_legal`), como combinado no plano.
- **Isolamento**: trechos e pergunta são escapados (`html.escape`) e delimitados por
  `<documentos>`/`<pergunta>`; o prompt de sistema declara que esse conteúdo é dado.
- Temperatura 0.

## Consequências

- Uma resposta correta, mas sem citação no formato `[n]`, é descartada: preferimos recusar a
  arriscar uma afirmação sem lastro.
- Trocar de provedor não exige mudar código.
