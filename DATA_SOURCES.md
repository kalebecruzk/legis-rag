# Fontes de dados

<!-- Arquivo gerado por `legisrag sources`. Não edite à mão: rode `make sources`. -->

Todo texto jurídico do LegisRAG vem exclusivamente das páginas oficiais do Planalto
(planalto.gov.br), de domínio público (Lei nº 9.610/1998, art. 8º, IV). O HTML coletado
fica versionado em `data/raw/` e o sha256 abaixo permite conferir que não foi alterado.

"Versão" indica a norma alteradora mais recente citada nas notas editoriais do próprio
texto do Planalto ("Redação dada por", "Incluído por", "Revogado por"). Medidas provisórias
podem aparecer mesmo quando perderam a eficácia; o Planalto marca esses trechos como riscados.

| Lei | Norma | URL oficial | Coletado em (UTC) | Versão | sha256 |
|---|---|---|---|---|---|
| LGPD | Lei nº 13.709, de 14 de agosto de 2018 | <https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm> | 2026-12-01T22:51:30Z | Texto atualizado do Planalto, com alterações até: Lei nº 15.452, de 2026 | `1dbef06710da3fd0…` |
| MCI | Lei nº 12.965, de 23 de abril de 2014 | <https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2014/lei/l12965.htm> | 2026-12-01T22:51:31Z | Texto atualizado do Planalto, com alterações até: Medida Provisória nº 1.068, de 2021 | `f6283b2322fc1738…` |
| CDC | Lei nº 8.078, de 11 de setembro de 1990 | <https://www.planalto.gov.br/ccivil_03/leis/l8078.htm> | 2026-12-01T22:51:32Z | Texto atualizado do Planalto, com alterações até: Medida Provisória nº 1.393, de 2026 | `10a270bc419f76f3…` |

## Detalhes

### LGPD - Lei Geral de Proteção de Dados Pessoais

- Arquivo: `data/raw/lgpd.html` (310252 bytes, sha256 `1dbef06710da3fd0e42400a3d5adf1bd58f4a4b6ac7e10f4ec317b3f18615400`)
- Artigos extraídos: 80 (73 vigentes)
- Normas alteradoras citadas no texto: Medida Provisória nº 869, de 2018; Lei nº 13.853, de 2019; Lei nº 14.010, de 2020; Medida Provisória nº 1.124, de 2022; Lei nº 14.460, de 2022; Medida Provisória nº 1.317, de 2025; Lei nº 15.352, de 2026
- Inconsistências na fonte (consideramos a norma do link):
  - Art. 55-A, caput: a nota diz "Redação dada pela Lei nº 15.452, de 2026", mas o link aponta para Lei nº 15.352, de 2026 (https://www.planalto.gov.br/ccivil_03/_Ato2023-2026/2026/Lei/L15352.htm#art1).

### MCI - Marco Civil da Internet

- Arquivo: `data/raw/mci.html` (119976 bytes, sha256 `f6283b2322fc173880449dec980f66a359de8ebc4e7bd4e119e456d92f1522ef`)
- Artigos extraídos: 37 (32 vigentes)
- Normas alteradoras citadas no texto: Lei nº 13.709, de 2018; Medida Provisória nº 1.068, de 2021

### CDC - Código de Defesa do Consumidor

- Arquivo: `data/raw/cdc.html` (207564 bytes, sha256 `10a270bc419f76f3d031fe2ed398941f8447d15ac2414a35a10221b88d71065d`)
- Artigos extraídos: 130 (118 vigentes)
- Normas alteradoras citadas no texto: Lei nº 8.656, de 1993; Lei nº 8.703, de 1993; Lei nº 8.884, de 1994; Lei nº 9.008, de 1995; Lei nº 9.870, de 1999; Lei nº 11.800, de 2008; Lei nº 11.989, de 2009; Lei nº 12.039, de 2009; Lei nº 12.741, de 2012; Lei nº 13.146, de 2015; Lei nº 13.425, de 2017; Lei nº 13.486, de 2017; Lei nº 14.181, de 2021; Medida Provisória nº 1.393, de 2026
