# Correções críticas da auditoria

Data: 14/12/2026. Escopo autorizado: corrigir defeitos críticos de seleção/revisão e o validador vulnerável identificado na auditoria. Os demais itens de cobertura e qualificação permanecem no plano separado.

| Achado | Correção | Verificação |
|---|---|---|
| A01: União Federal elegível | Expressão de polo ativo reconhece União Federal, inclusive com Fazenda Nacional e entre vários autores; menção como interessada permanece separada | Reproduções agora retornam Descartado; testes de variantes e Fazenda interessada |
| A02: recuo à primeira praça | Etapas declaradas são mantidas mesmo sem data ou valor; etapa posterior omitida no edital é preservada como pendente, sem atribuir a ela prova inexistente | Segunda etapa continua número 2 e bloqueia elegibilidade; teste adicional de etapa anunciada omitida |
| A03: revisão supera a si própria | Registrador retorna a evidência existente; resolver preserva sua própria evidência e evita duplicação do campo resolvido | Uma ou várias reaplicações, inclusive após consolidação e com duas decisões sucessivas, mantêm o resultado e o histórico |
| A04: fórmula adulterada aceita | Validador compara todas as fórmulas do Resumo com o contrato do modelo fornecido, incluindo extensão de intervalos e correção AC/AD. Calcula a soma dos mínimos independentemente | Rejeita contagem de descartes, intervalo reduzido, acréscimo indevido, constante e soma adulterada |

## Resultados

A suíte de regressão adicionada reproduziu 11 falhas antes da correção. Após as alterações, a suíte completa passou com **61 testes**. A verificação estática de erros críticos também passou.

As reproduções originais foram executadas novamente em pasta nova: output/auditoria_pos_correcao/reproducoes.json. A planilha adulterada da auditoria agora é rejeitada com erro em Resumo!B6; evidência em output/auditoria_pos_correcao/validador.json. Os artefatos da auditoria anterior foram preservados.

Reprocessamento offline: output/correcoes_criticas.xlsx, 0 elegíveis, 53 revisões, 91 descartes, 83 CNJs com ficha. A planilha foi reaberta pelo validador reforçado. Os 3 erros são limitações de cache/enriquecimento já registradas no relatório, não novas tentativas de rede. Nenhuma chamada paga nova foi feita.

## Limites deste fechamento

A validação de fórmulas usa o modelo fornecido como contrato; recálculo dos valores em cache depende de Excel/LibreOffice. Não foram concluídos nesta rodada os demais itens do plano, como aprofundamento processual, política de frescor, novos parsers e conversão de 25 oportunidades reais. O relatório original da auditoria continua válido como baseline histórico; este documento registra os achados corrigidos.
