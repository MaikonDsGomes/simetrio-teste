# Melhorias de recuperação e coleta — 14/12/2026

## Código implementado

- Consolidação de praças compara data e mínimo separadamente. Ausência de informação complementa; dois valores explícitos diferentes continuam sendo conflito.
- Reconciliação de classe original genérica com publicação oficial datada da fase executiva, conservando a classe anterior e sua evidência. Não resolve divergências entre classes executivas distintas nem suprime notícia de execução fiscal.
- Seleção e qualificação permanecem independentes. Foi removida a promoção excepcional de casos em revisão por `--sdd`, que dispensava verificações de seleção. A opção permanece compatível com os comandos existentes.
- Leitura de calendário único também em editais com seção DO LEILÃO, sem praças numeradas. A etapa posterior incompleta continua bloqueando o recuo à primeira.
- Recuperação de documentos e campos faltantes no detalhe Mega apenas quando o código do lote é confirmado.
- Grupo Lance segue os links de paginação de imóveis publicados pelo portal e registra páginas e lotes únicos examinados. O catálogo examinado publicou seis páginas e 80 lotes, sem afirmar que esse seja todo o acervo do leiloeiro.
- DJEN detecta páginas repetidas e registra quantidade de páginas e publicações examinadas.
- Novas execuções Mega arquivam o dataset bruto e avisam quando o Actor entrega menos resultados que o limite solicitado.
- Script `scripts/coletar_ampliado.ps1` parametriza coleta, chaves por ambiente, limites, histórico e reutilização de dataset Mega.

## Resultado real

Arquivo final `output/coleta_melhorias_final_20261214.xlsx`, com checklist em `output/coleta_melhorias_final_20261214/checklists_preliminares.pdf`.

| Resultado | Antes | Depois |
|---|---:|---:|
| Mapeados | 4 | 7 |
| Revisão | 51 | 47 |
| Descartados | 484 | 484 |

As rodadas têm universos ligeiramente diferentes devido à atualização da fonte. A rodada final coletou 541 registros antes da consolidação, contra 542 na anterior. Os lotes Zuk 38233, 38371 e 38204 foram recuperados. O 38048 permanece sem exequente identificado.

Foi executado um Actor Mega novo, run `LLscr0cU0KXhRaAh1`. O input confirmou maxResultados=3000, preço mínimo de R$ 2 milhões, imóveis judiciais em SP, sem modo incremental e teto de US$ 2. Retornou dez itens e reportou US$ 0,025 de uso. A segunda rodada reaproveitou esses dados. A Zuk recebeu 21 chamadas novas, sendo 15 PLP e seis PDP, e retornou 427 registros. Grupo Lance e DJEN reutilizaram respostas públicas disponíveis em cache; não se trata de atualização integral desses dois catálogos.

## Validação e limites

76 testes passaram, incluindo regressões para complemento de valor ausente, conflito real, etapa posterior incompleta, classe genérica superada por fase documentada e preservação de notícia de execução fiscal. Lint de erros F/E9 passou nos arquivos alterados. O validador da saída confirmou sete mapeados e soma de mínimos de R$ 39.437.579,57. Fórmulas foram conferidas estruturalmente; o recálculo visual exige Excel/LibreOffice.

Acesso direto à Mega retornou HTTP 403, preservado como limitação, sem contornar o bloqueio. Os nove candidatos acima do corte continuam sem CNJ/documentos suficientes. Permaneceram cinco erros de documentos na rodada final, com URLs e motivos nas pendências. As consultas DJEN por código não confirmaram esses imóveis. O PDF gerado contém 43 fichas de processos da fila operacional, incluindo os processos dos imóveis mapeados; não representa 43 imóveis elegíveis.

A meta de 25 não foi atingida. Faltam 18 imóveis confirmados. A ampliação solicitada ao Actor não aumentou a cobertura entregue pelo fornecedor. Recuperar os restantes exige documentos públicos adicionais, confirmação das pendências e/ou novas fontes; não há promoção por meta nem preenchimento presumido de preço, polo ativo ou objeto.
