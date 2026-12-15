# SDD de implementação — ampliar a coleta e iniciar a qualificação

## Objetivo e ponto de partida

Evoluir o coletor Python do projeto Simetrio Capital até produzir uma planilha com **pelo menos 25 imóveis únicos, elegíveis e vigentes na data da coleta**, com evidência pública, descartes justificados e andamento da qualificação por CNJ.

O piloto de 14/12/2026 registrou 7 elegíveis, 5 publicações descartadas e HTTP 403 nos canais diretos de Mega e Zuk. Seis imóveis vieram de exemplos reconferidos nos anúncios oficiais e um foi descoberto no DJEN e confirmado no anúncio da Zuk. Esse é um resultado histórico. A diferença de 18 imóveis orienta o planejamento, e a contagem final depende da revalidação dos sete. A execução de referência e os limites dos canais estão em [TESTES.md](TESTES.md) e [SDD.md](SDD.md).

O PDF do desafio e a planilha de exemplo definem as regras de seleção e o formato da entrega. O checklist e os exemplos orientam a qualificação jurídica. Nesta implementação, entregar o mapeamento e iniciar a qualificação pelos processos já identificados. A apresentação e o envio a terceiros estão fora do escopo.

## Referências no repositório

| Arquivo | Onde implementar ou verificar |
| --- | --- |
| coletor/main.py e coletor/fontes/__init__.py | Orquestração, opções de linha de comando e registro de fontes |
| coletor/fontes/base.py | Contrato de descoberta e extração com listar() e extrair(url) |
| coletor/fontes/zuk_gecko.py e geckoapi.py, na mesma pasta | Busca PLP, detalhes PDP, autenticação e cache |
| coletor/fontes/djen.py e entrada.py, na mesma pasta | Descoberta por editais, consulta por CNJ e importação de capturas verificadas |
| coletor/http.py | Rede, cache, limites e isolamento por domínio |
| coletor/modelos.py, filtros.py e dedupe.py | Lote, praça, elegibilidade, identidade do imóvel e conflitos |
| coletor/processo.py e planilha.py | Revisão por CNJ e exportação do modelo fornecido |
| dados/amostra_validada.csv e revisao_manual.csv | Dados do piloto e decisões manuais existentes |
| tests/ e TESTES.md | Cobertura automatizada e registro das execuções observadas |

## P0 — Reproduzir a base e medir a coleta

1. Rodar a suíte existente e reproduzir o piloto com os insumos disponíveis. Registrar data do cache, fontes acionadas, totais e falhas. Preservar os arquivos anteriores para comparação. O modo offline lê o cache do dia. Se o cache histórico estiver indisponível, registrar a limitação e verificar o fluxo com dados locais ou testes.
2. Ampliar a aba Execução para contar por canal, conforme aplicável, itens descobertos, detalhes lidos, falhas, registros sem evidência suficiente, imóveis distintos e novos elegíveis após deduplicação. Registrar quando a busca parou por teto de páginas ou requisições. No modo GeckoAPI, distinguir chamadas PLP e PDP de acertos de cache. Reportar custo estimado apenas quando a cobrança estiver documentada.
3. Manter a saída utilizável com fontes indisponíveis. Se uma falha ocorrer após uma página válida, preservar os resultados parciais. Um enriquecimento com falha mantém o lote com a pendência correspondente. Distinguir fonte desativada, falha, parcial, concluída e concluída sem resultados.

**Aceite.** Em teste controlado, uma fonte retorna 403 ou 429 e outra entrega lotes normalmente. A planilha é gerada, o erro aparece em Execução, e os lotes disponíveis continuam até a classificação. Um segundo teste cobre falha após uma primeira página bem-sucedida.

## P1 — Ampliar a descoberta e converter candidatos

1. **Zuk via GeckoAPI, quando houver chave e orçamento autorizados.** Reutilizar --zuk-api e --zuk-pdp. Usar PLP para descobrir lotes judiciais em SP. Usar PDP somente nos candidatos que podem atingir o corte ou cujo menor conjunto de campos faltantes impede decidir. Se houver várias praças e a última estiver incompleta, preservar o candidato para detalhamento. O mínimo da primeira praça e o valor de avaliação ficam fora da decisão de corte. Propor um teto de chamadas novas configurável e explícito antes da execução paga. Ao atingi-lo, preservar a fila pendente sem interromper os demais canais. Sem GECKO_API_KEY, seguir com os canais públicos e registrar a indisponibilidade da integração paga.
2. **Adicionar uma fonte direta adicional com teste real.** Fazer uma sondagem curta de Sodré Santoro e Grupo Lance, priorizando o canal cujo catálogo de imóveis judiciais de SP seja publicamente acessível e tenha paginação e links verificáveis de edital. Implementar o primeiro pelo contrato Fonte, com registro, teste de parser e desativação pelo CLI. Implementar o segundo se necessário para cobertura. Verificar Biasi como alternativa conforme disponibilidade. Se um portal bloquear a automação, registrar o resultado e continuar com os canais autorizados ou com importação de capturas conferidas. Evitar endpoints privados, login e contorno de controles de acesso.
3. **Aprimorar a descoberta do DJEN.** Reutilizar --descobrir-djen e a busca por CNJ. Identificar separadamente edital de abertura, retificação, suspensão e outros atos. Associar ao bem pela referência explícita ao lote, matrícula/CRI ou descrição inequívoca. Tratar ocorrências isoladas de data futura ou valor alto como pistas para Revisar. A publicação mais recente por data de disponibilização pode ser de outro bem ou de outro assunto no mesmo CNJ.
4. **Criar uma fila operacional de revisão.** Ordenar candidatos pelos critérios comprovados e pelas evidências faltantes. Para cada pendência, indicar campo, fonte tentada e link da consulta seguinte. Registrar as conferências da equipe no CSV, sem substituir evidência de uma fonte por inferências de outra. Agregadores podem apontar lotes adicionais. A confirmação vem do leiloeiro, do edital ou de ato oficial.

**Aceite.** Rodar um piloto reproduzível por fonte usada, registrar o resultado real e medir elegíveis incrementais e cobertura. Pelo menos uma fonte adicional deve ser tentada de ponta a ponta. Caso esteja indisponível, demonstrar a alternativa de coleta e distinguir integração testada com dados simulados de acesso público verificado.

## P2 — Fechar 25 imóveis e revalidar a entrega

1. Confirmar que cada imóvel fica em SP e pertence a processo válido do TJSP, com leilão judicial em execução ou cumprimento de sentença. Excluir venda direta, leilão extrajudicial, execução fiscal e Fazenda Pública no polo ativo. Execução **de título extrajudicial** pode originar leilão **judicial**. Fazenda Pública como terceira interessada, credora concorrente ou intimada exige registro conforme o papel identificado.
2. Comparar **R$ 2.000.000,00 inclusive** com o mínimo da última praça aplicável ao objeto ofertado. Praça única ou proposta judicial com etapa única usa o mínimo dessa etapa. Identificar imóvel inteiro, fração ideal ou direitos. Para percentual de avaliação, registrar a base, o ato que fixou a regra e o cálculo. Havendo conflito material entre edital e anúncio, exigir confirmação antes da contagem.
3. Conferir data e horário na referência de São Paulo. Aplicar a última retificação ou decisão pública pertinente ao imóvel. Excluir encerrados, cancelados e suspensos sem nova data. Se faltarem informações decisivas, encaminhar para Revisar. Em autos restritos, indisponíveis ou migrados, registrar a limitação e contar o imóvel se as fontes públicas sustentarem todos os critérios.
4. Deduplicar pelo bem, usando matrícula e cartório quando confirmados. Registrar URLs das demais plataformas e divergências. Vários imóveis elegíveis do mesmo CNJ contam individualmente. Vincular cada bem à mesma operação de crédito e preservar peculiaridades como fração, praça e penhora. Identidade incerta fica em Revisar até conferência.
5. Revalidação final. Revisar todos os imóveis contados, inclusive os sete do piloto, para confirmar vigência e ausência de conflitos decisivos. Registrar fonte, URL e data da conferência nos registros que sustentam a contagem. Manter descartes com motivo verificável. Conferir a contagem do Resumo com as linhas de Mapeamento e reabrir o arquivo gerado para validar fórmulas, links e abas.

**Aceite.** Mapeamento com pelo menos 25 imóveis únicos, vigentes e sustentados por evidência pública. Cada elegível deve ter referência da evidência para localização, identidade/CNJ, natureza, objeto, valor mínimo da última praça e vigência. A aba Revisar guarda pendências e Descartados guarda justificativas. Se o total ficar abaixo de 25, informar a quantidade alcançada, o déficit, as fontes já tentadas e os bloqueios observados. Manter a entrega identificada como parcial.

## P3 — Iniciar a qualificação em paralelo

1. Começar pelos sete imóveis da base e seus CNJs distintos, após revalidar a identificação. Consultar primeiro grau no e-SAJ ou eproc conforme o caso. Consultar segundo grau quando houver recurso relevante e acesso público. Registrar o sistema, a data, o link oficial e a limitação quando houver segredo, indisponibilidade ou migração sem confirmação posterior.
2. Preparar um checklist por CNJ, reaproveitando o mesmo checklist quando houver vários imóveis no processo, com identificação dos bens e fatos específicos. Usar os campos do PDF de checklist e guardar, por resposta, o documento/link, a data pertinente e o tipo de ato. Manter o CSV existente como entrada de revisão manual e preservar sua compatibilidade.
3. Priorizar identificação e classe, polos e cessões, último débito homologado com data-base, penhora, avaliação, efeito suspensivo, situação após migração e próximos atos. Distinguir credor do anúncio de exequente confirmado, valor da causa de débito homologado, avaliação homologada de mínimo anunciado, e calendário anunciado de determinação judicial. Registrar informação ausente com o estado apropriado do checklist. Ausência de evidência não basta para presumir inexistência.

**Aceite.** A planilha final indica o alcance da consulta para cada processo vinculado. O piloto de qualificação registra para cada CNJ inicial uma ficha com evidências, campos preenchidos e lacunas. A qualificação completa de todos os processos mapeados fica identificada como etapa posterior.

## Verificação e entrega

- Reutilizar os comandos existentes e explicitar no README qualquer opção acrescentada. Documentar credenciais e orçamento. DJEN funciona sem chave. GeckoAPI usa GECKO_API_KEY em variável de ambiente. DataJud permanece desativado neste fluxo de originação.
- Cobrir regressões com testes locais sem chamadas pagas. Incluir corte exatamente no limite, praça única, fração ideal, retificação e cancelamento, execução de título extrajudicial, Fazenda Pública em papéis distintos, mesma matrícula em dois canais e dois imóveis no mesmo CNJ. Incluir ausência de chave e limite de chamadas. Rodar pytest e registrar os resultados efetivos.
- Entregar código, instruções de execução, planilha gerada em caminho novo, evidências e relatório curto por canal. Informar quais canais foram efetivamente exercitados, quais dependeram de captura manual e quais ficaram bloqueados. Concluir pelo critério de 25 imóveis revalidados, com os passos restantes explícitos quando houver bloqueio.
