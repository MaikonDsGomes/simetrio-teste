# Plano de ação — coleta e relatório incremental

Status: proposta para aprovação. Este documento não altera o funcionamento do sistema.

## Objetivo

Manter uma base persistente de leilões conhecidos e produzir relatórios diários com foco em descobertas e alterações relevantes. A coleta continua verificando as fontes; documentos, consultas processuais e IA passam a ser priorizados conforme a novidade, a mudança e a necessidade de atualização.

Exemplo de aceite: uma primeira execução registra 500 itens únicos. A seguinte encontra os mesmos 500 e mais 10 inéditos. O relatório destaca os 10 novos, informa os 500 conhecidos e apresenta separadamente mudanças relevantes que tenham ocorrido nesses antigos. Os novos continuam sujeitos aos critérios atuais de elegibilidade e revisão; descobrir 10 não significa aprovar 10 oportunidades.

## Regras propostas

1. **Novo:** primeira descoberta pelo sistema no monitoramento em questão; não significa publicação recente na origem.
2. **Atualizado:** registro conhecido com mudança material em preço mínimo, praça/data, status, objeto ofertado, processo, documento relevante ou elegibilidade. Informar antes, depois e evidência.
3. **Sem alteração relevante:** registro conhecido, consultado novamente, sem mudança material. Datas de captura, ordenação de listas e ajustes de formatação não geram novidade.
4. **Identidade pendente:** não há evidência suficiente para afirmar se o registro é novo ou já conhecido. Encaminhar para revisão, sem contabilizá-lo como novidade confirmada.
5. **Não observado nesta execução:** o anúncio não apareceu no recorte consultado. Isso não comprova encerramento ou remoção; fontes parciais e limites de paginação ficam explícitos.
6. **Reaparecimento ou nova oferta:** um imóvel conhecido pode voltar a leilão. Preservar a identidade do bem e registrar o novo evento/oferta, sem ocultá-lo por já conhecer o imóvel.

A classificação incremental é independente de Elegível, Revisar e Descartado. Um item pode ser Novo + Revisar, por exemplo. Um antigo que passa de Revisar/Descartado para Elegível deve entrar nos destaques.

## Etapa 1 — Persistência e identidade

Criar um módulo de comparação reutilizável pelo pipeline e pela API. A API usará o MySQL existente; a execução local usará um armazenamento SQLite configurável com as mesmas regras. Evitar um histórico isolado por pasta de saída.

Persistir:

- Monitoramento: usuário, fontes e filtros, versão das regras e identificação da base de comparação.
- Bem conhecido: identificador interno, matrícula/cartório ou outra identidade documental segura.
- Anúncio/oferta: fonte, código do lote, URL normalizada e vínculos com o bem e com outras plataformas.
- Observação: execução, dados normalizados, evidências e horário real da captura.
- Evento: descoberta, mudança relevante, reaparecimento ou conflito, com valores anteriores e atuais.
- Processamento: análise válida, pendências e entregas, para permitir retomada.

Usar fonte + código e URL como identificadores do anúncio, conciliando plataformas pelas evidências do bem. CNJ sozinho não identifica imóvel. Divergências ficam em revisão; mudanças na própria identidade não devem fundir registros automaticamente.

Isolar o histórico por usuário/monitoramento. Mudança de filtros ou entrada de uma fonte deve aparecer como ampliação de cobertura, sem afirmar que os anúncios acabaram de ser publicados.

**Aceite:** o mesmo anúncio em dias diferentes mantém sua identidade; dois imóveis do mesmo processo permanecem distintos; o mesmo bem em duas plataformas não vira duas oportunidades novas quando houver identidade comprovada.

## Etapa 2 — Comparação entre execuções

Introduzir a comparação depois da normalização e conciliação dos candidatos e antes da seleção para análise aprofundada. Consolidar a classificação final após o enriquecimento e a avaliação de elegibilidade.

Criar uma assinatura dos campos materiais e dos documentos relevantes. Normalizar valores monetários, datas, espaços e URLs; excluir horários de coleta e outros metadados voláteis. Guardar as diferenças por campo, além da assinatura.

Quando disponível, comparar o conteúdo do documento, evitando tratar troca de URL temporária como alteração jurídica. Se a listagem não expõe mudanças do edital, a revalidação periódica precisa consultar o documento.

Registrar novos itens válidos de uma coleta parcial, acompanhados da cobertura observada. Não usar falha de fonte para concluir que os antigos desapareceram. Uma falha de IA mantém o evento pendente de análise para a próxima execução.

**Aceite:** 500 conhecidos + 10 inéditos gera 10 novos; mudanças apenas no horário de captura geram zero atualizações; mudança de preço informa antes/depois; falha de uma fonte preserva seu histórico.

## Etapa 3 — Prioridade e revalidação

Executar diariamente a descoberta nas fontes configuradas, respeitando paginação, bloqueios e orçamento. Não parar a coleta apenas por encontrar anúncios conhecidos: as fontes podem reordenar resultados.

Ordem proposta para documentos, enriquecimento e IA:

1. Novos candidatos potencialmente elegíveis.
2. Conhecidos com alterações relevantes ou nova oferta.
3. Pendências de execuções anteriores, inclusive falhas de análise.
4. Conhecidos com revalidação vencida ou praça próxima.

Parâmetros iniciais propostos: verificar diariamente os dados de listagem dos anúncios ativos; revalidar documentos e situação processual a cada 7 dias, com prioridade diária quando a praça estiver nos próximos 7 dias. Consultas continuam condicionadas à disponibilidade e aos limites de acesso. O relatório informa quando a verificação está vencida.

Compartilhar o cache de IA entre execuções do mesmo escopo, usando conteúdo relevante, modelo, prompt e esquema de validação na chave. Preservar a data original da análise e sua validade para o conteúdo atual. Atualizações meramente operacionais não devem provocar nova chamada.

Como os dossiês atuais agrupam imóveis por CNJ, uma mudança em um imóvel pode exigir reanálise do dossiê compartilhado. A seleção deve considerar essa dependência e identificar quais imóveis motivaram a chamada.

**Aceite:** conhecidos sem mudanças e com análise válida não provocam novas chamadas de IA; alteração material invalida a análise afetada; pendências são retomadas; a política de revalidação encontra mudanças ausentes da listagem.

## Etapa 4 — Relatórios e API

Manter a base completa no Excel e adicionar uma aba de novidades com tipo de evento, primeira descoberta, última verificação, elegibilidade, campos alterados e links de evidência.

Direcionar os PDFs diários para novos itens e alterações relevantes, preservando a separação atual entre mapeados e revisão. Referenciar a análise anterior quando ainda válida. Novos descartados aparecem nos totais e no Excel, sem exigir análise detalhada por IA.

Resumo diário proposto: novos descobertos, novos elegíveis, novos em revisão, novos descartados, atualizados, conhecidos sem alteração, identidades pendentes, análises pendentes e cobertura por fonte.

Exemplo: “10 novos: 6 elegíveis, 3 em revisão e 1 descartado. Outros 4 conhecidos tiveram alterações relevantes.”

Se não houver novidades, gerar resumo explícito e manter a verificação auditável. Relatórios vazios de novidades não devem parecer falha. Preservar a configuração atual de notificação, com mensagem adequada ao resultado.

Expor os mesmos totais no resumo da execução da API e permitir consultar itens por classificação incremental. Identificar no relatório o monitoramento, a referência de comparação, as limitações e a configuração aplicada.

**Aceite:** os totais do resumo, Excel, PDFs e API são conciliáveis; é possível consultar a base completa sem repetir todos os antigos nos destaques diários.

## Etapa 5 — Primeira execução, retomada e concorrência

Na primeira execução incremental, formar a base inicial e produzir um relatório identificado como carga inicial. Os itens dessa carga não serão apresentados nos dias seguintes como novas descobertas.

Permitir importar uma execução anterior como base, validando o que pode ser identificado com segurança. Distinguir data conhecida de captura e data de importação; não inventar primeira descoberta histórica. Registros sem identidade suficiente permanecem pendentes.

Separar observação, processamento e entrega: persistir uma descoberta não significa que ela já foi analisada ou entregue. Se um limite ou erro impedir sua análise, mantê-la na fila e visível como pendente. Se a entrega ao OneDrive falhar, repetir a entrega dos mesmos artefatos sem refazer a coleta ou criar novamente os eventos.

Definir unicidade de eventos e transações para que retentativas não dupliquem descobertas. Serializar execuções do mesmo monitoramento e proteger as gravações concorrentes no armazenamento.

Disponibilizar modo completo e modo incremental. Registrar o modo em cada execução e permitir desativar o incremental mantendo as saídas e o histórico já registrados.

**Aceite:** repetir uma tarefa não duplica itens/eventos; falha de IA não perde a novidade; falha de upload não consome outra análise; dois disparos simultâneos não anunciam o mesmo item como novo duas vezes.

## Etapa 6 — Validação e ativação

Testar cenários controlados: 500→510; nenhum novo; troca de anúncios mantendo o mesmo total; alteração de preço/data/status; novo elegível antes descartado; mesmo imóvel em fontes diferentes; identidade ambígua; reaparecimento/nova oferta; fonte parcial; mudança de cobertura; limite de orçamento; falha de IA; falha de entrega; retomada e concorrência.

Verificar também que coleta offline ou importação de snapshot não renova a data das evidências nem conta como verificação atual.

Ativar em duas fases:

1. Comparação em observação: gerar os indicadores incrementais mantendo a entrega completa atual. Conferir pelo menos duas execuções comparáveis e investigar divergências.
2. Entrega incremental: após os critérios de aceite, usar novidades e alterações como foco dos PDFs e manter o Excel completo disponível.

Medir itens únicos descobertos, eventos relevantes, cobertura, fila pendente, chamadas de documentos/processos/IA, acertos de cache e consumo observado quando disponível. A economia depende dos dados expostos por cada fonte e das revalidações necessárias; não há percentual garantido.

## Ordem de implementação e escopo de aprovação

1. Persistência, identidade e migrações.
2. Comparador e testes de eventos.
3. Integração com pipeline, fila e cache compartilhado de IA.
4. Relatórios, API e retomada de entrega.
5. Importação da base inicial, validação em observação e ativação configurável.

A aprovação deste plano autoriza implementar e validar o fluxo no projeto, incluindo as migrações e a documentação. Migrações em produção, execução paga e alteração de agendamentos ativos serão tratadas separadamente. A proposta não exige mudar os critérios atuais de elegibilidade.
