# Plano de ação para a entrega Simetrio Capital

A referência de seleção é a tabela “Critérios de seleção” e suas situações específicas nas páginas 1 e 2 do desafio. A planilha modelo orienta a apresentação. O checklist e os dois exemplos orientam a profundidade, a linguagem e a indicação de fontes.

| Ordem | Trabalho | Depende de | Resultado que permite avançar |
|---|---|---|---|
| 1 | Capturar anúncios e editais públicos. Na busca Zuk, usar SP e preço mínimo. Na Mega, usar o filtro do Actor e tentar o detalhe público quando faltar CNJ. | — | URL, fonte, data, identificação do lote e documento associado. O filtro comercial apenas reduz o universo de busca. |
| 2 | Identificar o imóvel em SP, o objeto anunciado, o CNJ do TJSP e o calendário vigente na coleta. Comparar anúncios do mesmo bem. | 1 | Uma linha por imóvel e links de todas as plataformas. Direitos ou frações ficam explícitos. Vários bens no mesmo processo mantêm sua identificação. |
| 3 | Ler a última praça, etapa única ou venda judicial por propostas. Quando houver percentual, documentar a avaliação do objeto, a regra e o cálculo. | 2 | Mínimo do bem, direito ou fração ofertados ≥ R$ 2 milhões, data futura e ausência de encerramento, cancelamento ou suspensão sem nova data. |
| 4 | Identificar execução ou cumprimento de sentença e conferir quem figura no polo ativo. | 2 | Excluir extrajudiciais, vendas diretas, execuções fiscais e Fazenda Pública ativa. Registrar o motivo. Uma menção à Fazenda exige identificar seu papel. |
| 5 | Conciliar identidades, preços, datas e partes. Conferir manualmente editais de múltiplos bens, CNJ divergente e casos ambíguos com página ou trecho. | 3 e 4 | Mapeamento com os casos sustentados. Revisar com pendências específicas. Descartados com motivo. A matrícula ajuda na identificação, e a evidência alternativa pode identificar o bem. |
| 6 | Preencher o checklist de cada processo selecionado e as particularidades de cada bem. Consultar atos públicos de primeiro e segundo graus e eproc quando aplicável. | 5 | Credor, débito, penhora, avaliação e situação acompanhados de fonte e, quando pertinente, data e tipo do ato. Registrar sistema, data e limitação em caso de segredo, indisponibilidade ou migração. |
| 7 | Medir o déficit, resolver as pendências dos lotes acima do corte e ampliar a descoberta em portais públicos até obter pelo menos 25 imóveis distintos com critérios comprovados. | 5; pode ocorrer junto de 6 | Repetir as etapas 2–6 para as novas oportunidades. Exemplos só contam após validação na data da coleta. |
| 8 | Conciliar os totais do Excel com o manifesto, revisar as fichas dos selecionados e preparar a apresentação de 20 minutos. | 6 e 7 | Código e instruções reproduzíveis, planilha com pelo menos 25 imóveis, descartes justificados, análise preliminar dos respectivos processos, fontes, limitações e indicação de etapas manuais. |

## Preenchimento dos campos

Usar **N/A** quando o campo efetivamente não se aplica. Por exemplo, o trânsito em julgado do título judicial pode ser marcado N/A numa execução de título extrajudicial cuja classe esteja documentada. Usar **Não identificado na fonte consultada** quando a informação é pertinente mas não pôde ser confirmada. Registrar impedimentos de acesso e a diligência realizada. Não transformar ausência de informação em inexistência de recurso, dívida ou gravame. Uma limitação de consulta não retira um imóvel cujos critérios de seleção estejam comprovados.

## Como reproduzir o reprocessamento realizado em 14/12/2026

A execução corrigida classificou 254 registros. A aba Mapeamento contém os lotes Zuk 38233, 38143 e 38371 e Grupo Lance 28161 e 29181. Os cinco têm CNJs distintos e fichas com os 77 campos do modelo. A soma dos mínimos é R$ 34.825.978,63. Permanecem 48 registros em revisão e 201 descartados. O déficit é de 20 imóveis. A etapa de enriquecimento registrou 5 falhas em PDF, 2 no DJEN e 10 no TJSP durante o uso das capturas locais. Os conflitos de CNJ e a vinculação de editais com vários bens seguem na fila de conferência. A execução não demonstrou a entrega completa dos 25 nem substitui a revisão das peças necessárias à análise preliminar.

Na raiz do projeto, com o ambiente preparado conforme o README e as capturas locais dessa data, executar em PowerShell:

```powershell
.\.venv\Scripts\python.exe -m coletor.main --fonte todas --offline --mega-apify --mega-apify-dataset output/coleta_ampliada_fresca_20261214/evidencias.json --zuk-api --zuk-pdp --paginas 20 --limite 800 --descobrir-djen --djen --djen-paginas 30 --djen-dias 90 --tjsp --segundo-grau --tjsp-max-processos 100 --pdf-max 100 --saida output/aderencia_desafio.xlsx
.\.venv\Scripts\python.exe -m coletor.validar_saida output/aderencia_desafio.xlsx
```

A execução utiliza cache diário e verifica vigência na data em que o coletor roda. O XLSX, o manifesto e as fichas arquivadas documentam o resultado daquela data. A confirmação de objeto, partes ou calendário em casos divergentes requer leitura do documento associado ao bem.
