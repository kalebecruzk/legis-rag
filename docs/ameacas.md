# Modelo de ameaças (resumo)

Escopo: API FastAPI e interface pública, pipeline de dados e integração opcional com um LLM
externo. Ativos: integridade do texto legal exibido, chaves de provedores de LLM, reputação
(respostas que pareçam parecer jurídico ou inventem lei).

| # | Ameaça | Vetor | Mitigação | Teste |
|---|---|---|---|---|
| A1 | Prompt injection indireta | Trecho recuperado contém ordens ("ignore as instruções…") | Trechos entram escapados em `<documentos>`; prompt de sistema declara que trechos e pergunta são **dados**; validação pós-geração descarta respostas sem citação `[n]` válida, com artigo ausente dos trechos ou com link fora das fontes oficiais | `tests/test_guard_injection.py` (LLM "obediente" com corpus envenenado) |
| A2 | Prompt injection direta | Pergunta tenta mudar regras ou fechar delimitadores | Pergunta escapada em `<pergunta>`; mesma validação de A1; limite de 500 caracteres | `test_question_side_injection_reaches_model_only_as_data` |
| A3 | Alucinação de lei | LLM cita artigo inexistente ou fora do contexto | Validação de citações e de menções a artigos; recusa com `SEM_BASE_LEGAL`; recusa antes do LLM quando a evidência é fraca | `test_invalid_answers_are_rejected`, `test_out_of_scope_never_calls_llm` |
| A4 | Adulteração do corpus | HTML alterado no repositório ou parser com bug | sha256 no manifesto; verificação literal de todo texto exibido contra a página coletada; CI "Corpus contra a fonte" | `test_every_displayed_text_exists_in_source`, `test_displayed_previous_wording_exists_in_collected_source` |
| A5 | Vazamento de chave | Chave no código, log ou histórico | Chave só por variável de ambiente/secret; `repr` dos clientes oculta a chave; erros do provedor não ecoam a resposta; gitleaks no pre-commit e no CI | `test_openai_compatible_request_and_response` |
| A6 | Phishing via resposta | LLM induzido a inserir links | Só são aceitos links idênticos às URLs oficiais dos trechos | `test_invalid_answers_are_rejected` |
| A7 | Abuso de custo / DoS | Muitas perguntas longas na API pública | Limite de tamanho e de `k`; LLM opcional e desligado por padrão; sem LLM o custo é só CPU local | `test_ask_validation` |
| A8 | Uso como parecer jurídico | Usuário toma a resposta como aconselhamento | Aviso fixo "Informação educativa, não é parecer jurídico." em toda resposta, inclusive recusas | `test_ask_returns_citations_with_disclaimer` |

## Riscos aceitos

- A validação é sintática: uma resposta pode citar `[1]` e ainda assim distorcer o trecho. A
  fidelidade semântica é medida no marco 4 (LLM-juiz manual e métricas de recusa).
- Não há hospedagem pública ([ADR 0010](adr/0010-sem-hospedagem-publica.md)): o serviço roda localmente. Quem o expuser deve colocar rate limiting e TLS num proxy reverso.
