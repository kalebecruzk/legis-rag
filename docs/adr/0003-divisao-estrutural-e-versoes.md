# ADR 0003: Divisão pela estrutura legal e redações anteriores

- Status: aceita
- Data: 2026-12-01

## Contexto

Dividir lei por tamanho fixo corta artigos no meio e impede citar o dispositivo exato. O
Planalto publica o texto atualizado mantendo as redações anteriores riscadas, com notas como
"(Redação dada pela Lei nº ...)".

## Decisão

- O HTML é lido de forma linear: cada `<p>` vira um bloco (um `<br>` também separa quando a
  linha seguinte começa outro dispositivo); trechos dentro de `<strike>`, `<s>`, `<del>` ou com
  `text-decoration: line-through` são marcados como riscados. Um bloco com pelo menos 60%
  do texto riscado, ou cujo texto não riscado é só nota editorial, é redação anterior.
- Cabeçalhos riscados não alteram a hierarquia. Texto em `<blockquote>` (dispositivos de
  outra lei transcritos por artigos que a alteram) fica no dispositivo que o introduz.
- Quando o texto de uma nota diverge do link (ex.: "Lei nº 15.452" apontando para
  `L15352.htm`), a nota é exibida como está e a divergência fica registrada em
  `DATA_SOURCES.md`; a versão usa a norma do link.
- O parser monta a árvore artigo > caput/parágrafo > inciso > alínea > item, guardando título,
  capítulo e seção, a âncora HTML do Planalto e as notas editoriais (separadas do corpo só
  quando estão no fim, para que o corpo continue sendo um trecho contíguo da fonte).
- Redações riscadas são ligadas ao dispositivo vigente de mesmo rótulo no mesmo artigo. Se
  não houver dispositivo vigente correspondente, o dispositivo fica com situação
  `historico` (revogado, renumerado ou criado por MP não convertida) e não é indexado.
- Unidade de recuperação: o caput com seus incisos, ou um parágrafo com seus incisos. Só
  quando passa de 1.800 caracteres é dividida, e pela estrutura (um trecho por filho, com o
  texto do pai como contexto).

## Consequências

- Toda resposta pode citar "LGPD, art. 7º, § 3º" com link para a âncora oficial.
- O modo de comparação de versões mostra apenas redações que o Planalto mantém riscadas;
  versões que o Planalto removeu da página não são reconstruídas.
- Trechos riscados muito curtos dentro de texto vigente (ex.: `§ 1<s>º</s>`) são mantidos
  como artefatos de edição.
