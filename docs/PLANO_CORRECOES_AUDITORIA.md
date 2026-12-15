# Plano de implementação após auditoria de aderência

Proposta para aprovação. Base: docs/AUDITORIA_ADERENCIA_2026-12-14.md. Esta rodada produziu auditoria e plano; o código de produção permanece como auditado. A implementação deve seguir os marcos abaixo e preservar os outputs existentes.

## Objetivo e critérios finais

Entregar código reproduzível que aplica corretamente os critérios do PDF, planilha com pelo menos 25 imóveis únicos elegíveis, análises preliminares dos CNJs respectivos com evidências e limitações reais, e dados prontos para a apresentação. A seleção do imóvel e a profundidade da análise jurídica são dimensões separadas: um processo migrado/restrito não obriga excluir um imóvel com critérios públicos comprovados.

Uma etapa só é concluída quando o comportamento é comprovado no código e nos artefatos. Quantidade de linhas de checklist ou número de testes não substitui os aceites.

## Sequência, dependências e entregas

| ID | Prioridade / atividade | Antecessores | Sucessores | Aceite concreto |
|---|---|---|---|---|
| T0 | P0: congelar baseline e converter achados em regressões | — | T1, T2, T3, T9 | Preservar 0/53/91 e fixtures; testes demonstram os quatro achados antes da correção |
| T1 | P0: consolidar contrato de critérios e estados | T0 | T4, T5, T6 | Separar imóvel/processo/operação, fonte/papel do credor, anúncio/ato, pesquisado/não pesquisado; matriz revisada conforme o PDF |
| T2 | P0: corrigir seleção e praças | T0 | T4, T7 | União Federal e variantes do polo público não passam; etapas incompletas são preservadas e não há recuo ao mínimo da primeira praça |
| T3 | P0: corrigir revisão persistente | T0 | T4, T7 | Aplicar uma ou várias vezes produz o mesmo estado; resolução não supera a si própria, não limpa conflitos alheios nem perde prova no merge |
| T4 | P1: corrigir evidências, datas e consolidação | T1, T2, T3 | T7, T8, T10 | Captura original distinta de reprocessamento, data do ato e verificação da vigência; dados estáveis podem apoiar análise com idade documentada; conflitos explícitos e prova por campo |
| T5 | P1: qualificar consulta TJSP e movimentos | T1 | T8, T10 | Capa, partes, movimentos e links reais extraídos; eproc nativo quando acessível; restrições manuais tipadas; principal/apensos/recursos identificados sem login |
| T6 | P1: completar documentos por bem | T1 | T7, T8, T10 | Objeto inteiro/direitos/fração, identificação, última praça e mínimo com fonte; separar ID de anúncio do número do lote; multibens e OCR com associação/conferência verificável |
| T7 | P1: fila incremental e política de revalidação | T2, T3, T4, T6 | T10 | Retomar candidatos não resolvidos; priorizar potencial acima do corte e menor conjunto de pendências; orçamento/tetos não repetem somente os primeiros registros |
| T8 | P1: gerar análise jurídica descritiva e checklist correto | T4, T5, T6 | T9, T10 | Campos coletados chegam ao lugar certo, com ato/data-base e fonte específica; sem misturar anúncio, credor atual, avaliação e débito; resumo por CNJ com particularidades por bem |
| T9 | P1: fortalecer XLSX e validador semântico | T0, T8 | T11 | Fórmulas e indicadores conferidos contra cálculo independente; consultas/processos distintos corretos; testes de adulteração falham; layout legível e checklists conciliados |
| T10 | P1: ampliar coleta e concluir conferências até 25 | T4, T5, T6, T7, T8 | T11 | 25 identidades únicas com critérios sustentados; todos os CNJs com alcance e pendências da análise; base histórica reconferida de fato |
| T11 | P1: auditoria final de aceitação | T9, T10 | T12 | Auditoria dos 25, descarte justificado, rastreabilidade e ausência de conflitos decisivos; execução limpa e reabertura/recálculo da planilha verificados |
| T12 | P2: empacotar entrega e material de apresentação | T11 | Evoluções posteriores | Código/instruções, dataset final, análises, demonstração e apresentação de 20 minutos; qualquer envio depende de autorização explícita |

As tarefas T2 e T3 podem avançar de forma independente depois de T0. T5 e T6 também podem avançar em paralelo lógico depois de T1. Isso descreve dependências do trabalho; não pressupõe delegação nem contratação de serviços.

## Marco 1 — Recuperar correção antes de ampliar volume

Corrigir os três defeitos P0 e validar o portão de seleção. Os testes devem incluir União Federal com sufixos, Fazenda como interessada, vários autores, última etapa sem data, sem valor ou com OCR inconclusivo, etapa única, fração, revisão repetida antes/depois do merge e reprodução de resultados.

A rotina não poderá emitir Elegível para os contraexemplos encontrados. A revisão não poderá degradar sua própria evidência. As regras devem estar documentadas sem depender do formato de uma denominação específica.

## Marco 2 — Melhorar a informação que já é coletada

1. Guardar captura original, consulta ao vivo, leitura de cache, data do ato e última confirmação em campos distintos. Definir validade por tipo de fato e risco; não presumir vigência pela simples abertura da página.
2. Normalizar status de consulta e tipo/papel do credor. Manter anúncio e exequente processual em campos diferentes, com linha do tempo de cessões e fonte.
3. Completar a associação por imóvel: matrícula/serventia/município ou identidade alternativa documentada. Distinguir código da plataforma, número do lote e objeto ofertado.
4. Extrair movimentos nos layouts efetivamente disponíveis. Para migração, consultar o destino público e registrar alcance. Captcha/login/segredo continuam sem contorno, com tarefa assistida precisa.
5. Fazer as informações de praça e consulta existentes alimentarem os campos corretos do checklist. Corrigir URLs de leiloeiro/plataforma que hoje apontam para páginas processuais.

Aceite: a reexecução melhora o preenchimento com evidências corretas, preserva histórico e não afirma que pesquisou um campo quando apenas esgotou o limite.

## Marco 3 — Aproximar as análises dos exemplos

Usar os dois processos dos exemplos como benchmark sem copiar os valores do PDF para a base atual. Buscar, onde publicamente disponível, origem do crédito, cessões, decisões de débito homologado/data-base e abatimentos, penhora, avaliação, bem de família, recursos e efeitos. Divergência histórica é informação a registrar, não autorização para escolher um número conveniente.

Implementar respostas estruturadas e uma cronologia por CNJ. Registrar o documento e o ato de cada conclusão; distinguir 'trecho candidato' de 'fato confirmado'. Gerar um resumo descritivo com situação, fatos materiais e diligências, sem recomendar investimento ou precificar o crédito.

Aceite nos dois casos: cada fato relevante do benchmark tem extração atual verificada, divergência explicada por fonte/ato ou limitação específica documentada. Onde houver acesso público não basta retornar 77 linhas majoritariamente vazias. Onde não houver acesso, a limitação é válida e o imóvel não precisa ser substituído por esse único motivo.

## Marco 4 — Conversão e cobertura

Executar a fila em lotes incrementais, preferindo candidatos acima do corte ou cuja pequena lacuna permita decidir. Não consumir o teto repetidamente com documentos já analisados. Medir por fonte: candidatos, bem identificado, detalhe extraído, filtro objetivo, lacunas, revalidados e elegíveis incrementais.

Começar com fontes existentes e cache. Ampliar o número de documentos/consultas públicos quando necessário. Novas chamadas Gecko exigem teto explícito de orçamento; nenhum valor monetário é assumido por este plano. Caso o universo permaneça insuficiente, implementar uma fonte adicional verificada e manter captura pública assistida como alternativa identificada.

A meta de 25 é critério de entrega, não estimativa de disponibilidade. Se as fontes forem insuficientes, preservar o resultado parcial, o déficit e os bloqueios observados, sem fabricar exemplos ou presumir valores.

## Marco 5 — Saída, qualidade e aceitação

- Mapeamento deve ter 25 bens únicos, cada um com SP/TJSP, natureza/classe, objeto, último mínimo aplicável >= R$ 2 milhões, vigência e polo ativo sustentados.
- Cada CNJ associado deve ter checklist e resumo com fontes e limites; vários imóveis compartilham a análise processual preservando particularidades.
- Descartados devem conter motivo verificável; Revisar deve apontar campo, tentativa, próximo passo e prioridade sem redundância desnecessária.
- Resumo deve conciliar imóveis e CNJs distintos; estados livres de consulta não podem escapar de COUNTIF.
- O validador precisa rejeitar fórmula de contagem adulterada, evidência quebrada, dupla identidade, divergência de datas/mínimos e falta de checklist de processo selecionado.
- Verificar legibilidade, wrapping, larguras e impressão em Excel/LibreOffice quando disponível. Validar recálculo em cópia controlada; ausência do motor precisa estar indicada.
- Entregar instruções de instalação testadas, artefatos consistentes e histórico de execuções. Preparar apresentação somente com resultados efetivamente obtidos.

## Organização das entregas para revisão

1. Pacote A: correções P0, novas regressões e comparação antes/depois.
2. Pacote B: consulta/documentos/qualificação nos dois casos de referência, com demonstração da proveniência.
3. Pacote C: fila incremental, XLSX/validador e piloto ampliado.
4. Pacote D: 25 oportunidades auditadas, análises associadas e preparação da entrega final.

Não é necessário reescrever toda a aplicação. Ambiente, adaptadores, cache, orçamento, exportação básica e parte dos parsers podem ser reaproveitados. A prioridade é corrigir a decisão, fazer os dados chegarem corretamente à análise e medir conversão real antes de investir em interface, LLM genérico ou grande expansão de fontes.
