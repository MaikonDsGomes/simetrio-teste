# Auditoria do Mapeamento — 14/12/2026

Referência normativa da entrega — Desafio técnico Simetrio Capital, pp. 1–3. Base — output/coleta_ampliada_fresca_20261214.xlsx e evidencias.json da pasta homônima. Inspeção de código, contagem de registros, confronto com documentos arquivados e conferência dos hashes SHA-256 dos 79 PDFs armazenados (79 correspondências). Sem nova coleta. A correspondência comprova integridade local, não a associação ao bem nem a vigência atual.

## Resultado

254 registros de origem, 208 descartados, 46 em revisão, 0 no Mapeamento. Não são necessariamente 254 imóveis distintos. O campo objeto foi preenchido em apenas 1 dos 254, fora da revisão. Todos os 46 pendentes esbarram em filtros.py e evidencias.py pelo mesmo campo. A segunda mensagem sobre objeto repete a primeira lacuna. planilha.py exporta só elegíveis para Mapeamento. O resumo calcula os indicadores de elegíveis a partir dessa aba. Nenhum checklist completo é exigido pela função de seleção.

| Fonte | Lidos | Descartados | Revisar | Em revisão com mínimo ≥ R$ 2 milhões | Desses, com CNJ |
|---|---:|---:|---:|---:|---:|
| Grupo Lance | 80 | 53 | 27 | 2 | 2 |
| Zuk | 153 | 148 | 5 | 5 | 5 |
| Mega via Apify | 11 | 0 | 11 | 10 | 0 |
| DJEN | 10 | 7 | 3 | 0 | 0 |
| Total | 254 | 208 | 46 | 17 | 7 |

Motivos de descarte sobrepostos — 182 abaixo do corte, 25 fiscais ou Fazenda ativa, 7 por natureza, 3 sem praça futura, 1 sem vínculo TJSP e 1 extrajudicial ou venda direta. São decisões registradas pelo programa. A auditoria não confirmou individualmente cada descarte.

## Achados e prioridades

1. **Objeto e preço.** Em documentos.py, linhas 205–220, padrões estreitos deixam de aproveitar descrições comuns. Grupo Lance 28161 e 29181 só têm bloqueio de objeto. O primeiro edital descreve uma propriedade rural em Lins, distrito de Guapiranga, e fixa 77% de R$ 10.440.000,00. O segundo descreve um terreno com casa e fixa 80% da avaliação atualizada de R$ 7.196.452,03. Conferir extensão da alienação, restrições, atualização e vínculo com a matrícula antes de aceitar. Corrigir também a cidade do 28161, gravada como Guapiranga. Extrair descrição e qualificador jurídico separadamente. Ausência de menção a fração não comprova propriedade integral.
2. **Identidade Zuk.** Em fontes/zuk_gecko.py a expressão exige a palavra matrícula e captura o cartório depois de CRI, perdendo o ordinal. Os anúncios informam 38233 — 34.967, 1º CRI Cotia, 38143 — 73.987, 15º CRI São Paulo, 38371 — 39.146, 1º CRI Campinas, 38048 — 50.334, 2º CRI São Paulo, 38204 — 13.790, 1º CRI Cotia. Todos os cinco editais tiveram acesso automatizado impedido por robots.txt. Preservar os registros do anúncio e procurar descrição e atos em fontes públicas permitidas. Os três primeiros dependem de objeto e identidade. No 38048 falta também autor e no 38204 há conflito de classe.
3. **Praças do Grupo Lance.** Dos 25 sem mínimo, as pendências indicam 8 conflitos de CNJ, 5 editais com vários lotes, 8 sem numeração reconhecida e 4 com mínimo ambíguo. Em 24192, 17236, 22427 e 22852 há 1º e 2º leilões no texto, apesar da mensagem. documentos.py busca a primeira seção DO LEILÃO e restringe a busca a esse trecho. No 24192 o trecho selecionado trata da condução, e o documento especifica nua propriedade. Ler o calendário completo, associar a avaliação correta e registrar a página. Isso pode gerar descartes adicionais. No 17278 o anúncio aponta Peruíbe e o PDF arquivado trata de Guarujá com outro CNJ. Verificar a origem da divergência antes de associar. Não atribuir automaticamente erro ao portal.
4. **Mega e DJEN.** A integração Mega não entregou CNJ em nenhum dos 11 registros. O título J131215 contém direitos sobre 37,19%, informação que não chegou ao objeto. Buscar edital e processo vinculados ao lote. Os três registros DJEN pendentes não têm cidade, mínimo ou data final. Uma publicação isolada não identifica necessariamente outro imóvel.
5. **Regras.** O PDF exige imóvel em SP, TJSP, execução ou cumprimento de sentença, natureza judicial, etapa futura válida e preço mínimo do objeto ofertado. Exclui venda direta, extrajudicial, execução fiscal e Fazenda ativa. Aceita direitos, fração, etapa única e propostas judiciais no corte. Exige deduplicar imóveis e tratar separadamente bens do mesmo CNJ. A exigência de evidência do mesmo dia para todo campo e de matrícula mais cartório ou identidade alternativa específica é interna. Preservar prova histórica de fatos estáveis, revalidar vigência e conflitos e admitir identificação alternativa documentada. Não promover registro sem prova suficiente. Conferir exclusões por palavras isoladas de classe contra a execução efetiva.
6. **Rastreabilidade.** Em planilha.py, row_for atribui DataJud por data de consulta mesmo com e-SAJ registrado no JSON. Usar o sistema real. Exibir o total em revisão e as lacunas também no Resumo, separado da meta. Segredo, migração e indisponibilidade devem constar na qualificação com sistema, data e motivo. O desafio admite análise limitada quando a seleção está comprovada.

## Critério de encerramento

Reprocessar primeiro os dois casos Grupo Lance e os cinco Zuk com evidências por campo. Conferir preços e identificar duplicidades antes de contar. Mesmo que os 17 com preço suficiente sejam aceitos, faltariam pelo menos 8 imóveis entre os demais ou em novas fontes. A meta continua em 0 de 25 comprovados pela execução auditada.
