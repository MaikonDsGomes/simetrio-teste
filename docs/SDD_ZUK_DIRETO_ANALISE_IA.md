# SDD — Zuk direta e análise preliminar por IA

**Status:** aprovado e implementado. Validação documental e automatizada realizada em 15/12/2026. Gemini aguarda chave, modelo e preços configurados; Zuk direta retornou HTTP 403 na consulta real. Ver `IMPLEMENTACAO_ZUK_IA.md` para resultados e limitações.

## 1. Objetivo e fluxo final

Executar a aplicação por um comando, coletar anúncios nas fontes existentes e na Zuk direta, enriquecer os processos em fontes públicas, gerar o Excel e produzir dois PDFs de análise preliminar por IA com evidências.

```text
Configuração e verificação dos acessos
  → Coleta das fontes, incluindo Mega e Zuk diretas
  → Extração dos anúncios e documentos públicos
  → Consultas por CNJ no TJSP/e-SAJ, eproc e DJEN
  → Normalização, cruzamento, deduplicação e seleção
  → Excel com Mapeamento, Revisar, Descartados e demais abas existentes
  → Dossiês dos casos selecionados para IA
  → Análise estruturada Gemini e validação das respostas
  → analise_preliminar_mapeados.pdf
  → triagem_preliminar_revisao.pdf
  → Relatório de execução, custos, fontes e pendências
```

A IA entra depois da classificação. Ela organiza a análise preliminar e aponta pendências; a seleção dos imóveis continua nas regras verificáveis do coletor. Eventual nova informação extraída pela IA fica como proposta de evidência, sem promoção automática entre abas.

## 2. Referências e critérios preservados

Usar como referência o desafio original e os arquivos de apoio:

- `Checklist de qualificacao processual - Simetrio Capital.pdf`: todos os campos, instruções de preenchimento e nove blocos.
- `Exemplos de analise preliminar - Simetrio Capital.pdf`: resumo executivo, checklist com evidências e pendências para aprofundamento.

Os exemplos orientam conteúdo e apresentação. Seus nomes, valores, decisões e datas não serão copiados para um processo sem fonte própria coletada e conferida pela aplicação.

Permanecem os critérios do desafio: imóvel em SP vinculado ao TJSP; leilão judicial em execução ou cumprimento de sentença; mínimo da última etapa anunciada igual ou superior a R$ 2 milhões; objeto efetivamente ofertado identificado; exclusão de execução fiscal e Fazenda Pública no polo ativo; praça futura e status compatível. Aplicar praça única, direitos/frações e deduplicação conforme as regras já aprovadas.

Qualificação parcial, acesso restrito ou migração são registrados como limitações, sem descarte automático de imóvel cujos critérios de seleção estejam comprovados.

## 3. Zuk como fonte direta adicional

Entrada inicial fornecida:

`http://portalzuk.com.br/leilao-de-imoveis/tl/todos-imoveis/leilao-judicial/u/sp?precoInicio=2000000&precoFim=22704720`

### Comportamento

1. Normalizar para HTTPS e aceitar os redirecionamentos públicos observados do próprio portal.
2. Fixar `precoInicio=2000000` e retirar `precoFim`, mantendo os filtros de judicial e SP.
3. Validar o comportamento real do filtro, a paginação e o conteúdo renderizado.
4. Generalizar o transporte de navegador existente para uma lista explícita de domínios Mega/Zuk, sem permitir navegação arbitrária.
5. Coletar cada anúncio uma vez e descobrir outros lotes explicitamente vinculados quando houver links públicos, sem transferir valores entre eles.
6. Arquivar HTML, URL, data e modo de coleta. Interromper bloqueios, captcha ou exigência de autenticação e registrar a limitação.

O conector será um canal adicional à Gecko, com seleção configurável. Identificar `Zuk / Site` e `Zuk / GeckoAPI` na execução e consolidar o mesmo imóvel sem duplicar contagem. A falha de um canal preserva resultados dos outros.

### Campos a extrair quando expostos

Código e URL do lote, título, natureza, status, endereço/cidade/UF, categoria, descrição, objeto ou fração, matrícula/cartório, CNJ, vara, partes anunciadas, leiloeiro, avaliação anunciada, datas e mínimos de todas as etapas, ocupação, débitos e condições anunciadas, links de edital, matrícula, laudo e processo.

O filtro de preço só descobre candidatos. Conferir o mínimo da última etapa no anúncio e nos documentos disponíveis. Valor de avaliação, causa, dívida, lance atual e preço de outro lote não substituem esse mínimo.

## 4. Enriquecimento processual e dossiê de evidências

### Consultas

- Validar e normalizar CNJ antes de consultar.
- Consultar capa e movimentações públicas do e-SAJ/TJSP de primeiro grau.
- Consultar eproc quando a fonte indicar migração ou a consulta pública direcionar para ele.
- Consultar principal, incidentes e recursos de segundo grau explicitamente identificados e relevantes, com limites configuráveis. Separar processos relacionados de precedentes citados.
- Consultar DJEN para complementar atos, editais, retificações e informações processuais.
- Recuperar os documentos públicos acessíveis e executar extração/OCR quando necessário. Não utilizar login de advogado nem contornar controles de acesso.

### Dossiê canônico

Montar um dossiê por CNJ, com os imóveis vinculados individualizados. Sem CNJ, montar um dossiê por lote para a triagem de revisão.

Cada informação relevante deve ter identificação do campo e do imóvel/processo, valor ou texto, estado, URL, fonte, data da consulta, data/tipo do ato quando disponíveis, página e trecho do documento quando aplicáveis, método de extração e vínculo com a evidência arquivada.

Conservar diferenças entre credor anunciado e último credor identificado, valor da causa e débito, avaliação anunciada e homologada, informação histórica e situação atual, leilão anunciado e confirmado judicialmente. Não presumir saldo atualizado, vigência de efeito suspensivo ou cancelamento do leilão a partir de migração do processo.

Registrar tentativas sem resultado, fonte inacessível, OCR insuficiente, documentos truncados e limites atingidos. Dados restritos não serão apresentados como inexistentes.

## 5. Grupos enviados à IA

| Grupo | Inclusão | Produto |
|---|---|---|
| Mapeados | Todos os imóveis efetivamente classificados em Mapeamento, com corte inclusivo de R$ 2 milhões | Análise completa por processo e particularidades dos bens mapeados |
| Revisão acima do corte | Imóveis em Revisar com mínimo anunciado numérico da última etapa superior a R$ 2 milhões, mesmo pendente de confirmação | Triagem resumida por imóvel e contexto processual disponível |
| Outros | Descartados e revisões sem referência de mínimo da última etapa acima do corte | Excel, evidências e fila existentes, sem chamada à IA por padrão |

Para revisão, usar `> R$ 2.000.000`, conforme a solicitação. Para seleção do desafio, manter `>= R$ 2.000.000`. Esses recortes serão explícitos na configuração e no relatório.

Se a etapa posterior estiver sem preço, não usar a primeira como substituta para entrar no grupo de IA. Avaliação, causa e débito também não habilitam a entrada. Um mínimo anunciado com evidência, mas ainda não corroborado, entra na triagem com essa ressalva.

Analisar o processo uma vez e reutilizar a parte comum entre imóveis e PDFs, mantendo particularidades por bem. Caso um CNJ tenha imóveis mapeados e imóveis em revisão, cada PDF exibirá somente os bens do seu grupo.

## 6. Integração Gemini

### Arquitetura proposta

- SDK oficial Python `google-genai`, método `models.generate_content` e resposta JSON estruturada por schema validado com Pydantic. Provedor alterado para Gemini por solicitação do usuário em 15/12/2026.
- `GEMINI_API_KEY` no ambiente local, sem chave em código, logs, planilhas ou PDFs.
- Modelo configurável em `GEMINI_MODEL`, escolhido e validado na implementação conforme acesso da conta e suporte a saída estruturada.
- Prompt versionado, catálogo dos campos do checklist e dossiê de evidências como entradas.
- Documentos coletados tratados como dados de referência, sem autoridade para alterar instruções ou executar ações.
- IA sem acesso para modificar classificação, efetuar lances, autenticar ou executar comandos.

### Contrato de saída

Identificação do caso, resumo executivo, nove blocos do checklist, respostas por campo, estado da informação, referências às evidências, controvérsias documentadas, limitações, pendências e próximos passos de diligência. A triagem de revisão inclui os motivos determinísticos de não mapeamento por imóvel e a informação necessária para resolvê-los.

Cada afirmação factual relevante precisa referenciar IDs existentes no dossiê. Validar também valores, datas, identidade do bem e suporte nas fontes, além do schema. Referência inválida ou afirmação material sem suporte será rejeitada ou marcada para revisão, sem ser publicada como confirmada.

### Instruções essenciais à IA

1. Usar somente as evidências disponibilizadas para aquele caso e bem.
2. Preencher todos os campos do checklist dos mapeados, sem inventar respostas para completar o formulário.
3. Usar `N/A` apenas quando a não aplicabilidade estiver justificada.
4. Usar `Não identificado na fonte consultada` para informação não localizada.
5. Usar `Não confirmado após a migração` quando não houver confirmação posterior acessível.
6. Distinguir fato identificado, cálculo verificável, informação não confirmada e controvérsia.
7. Apresentar cronologia, datas-base, fonte e tipo do ato, preservando limites de atualidade.
8. Não tratar notícia de recurso como efeito suspensivo vigente nem ausência de decisão acessível como inexistência de decisão.
9. Não transformar avaliação em lance mínimo, causa em débito ou débito histórico em saldo atual.
10. Produzir análise descritiva e diligências concretas. A triagem deve ajudar o analista a priorizar a investigação pelos dados disponíveis e impedimentos identificados, sem recomendação de investimento ou precificação do crédito.

### Custos e confiabilidade

Cache por hash do dossiê, modelo, prompt, schema e data de referência. Limites de casos, concorrência, tokens e orçamento configuráveis. Reservar orçamento com estimativa conservadora antes das chamadas, registrar uso efetivo e interromper novas chamadas quando o limite for atingido.

Tratar timeout, 429, indisponibilidade, recusa, saída incompleta e resposta inválida. Retentar apenas falhas transitórias, com limite. Retomar casos pendentes sem repetir análises válidas de dossiês inalterados. Registrar estado e causa por caso.

## 7. Excel e dois PDFs

### Excel

Gerar normalmente todas as abas existentes antes das chamadas à IA, preservando fórmulas e contagens. Acrescentar rastreabilidade da fonte Zuk direta e status da análise IA. Ao concluir a etapa IA, acrescentar status, resumo breve e referência ao relatório, sem alterar as decisões de seleção por texto livre do modelo.

### PDF 1 — `analise_preliminar_mapeados.pdf`

Somente casos dos imóveis mapeados. Uma análise por processo, identificando os bens correspondentes:

1. Identificação, fontes/sistemas consultados, data da consulta e última informação disponível.
2. Resumo executivo no padrão dos exemplos: crédito, credor, bem, controvérsias e situação.
3. Checklist completo com os nove blocos: Identificação; Partes; Crédito; Litígio e defesas; Bens e constrições; Avaliação; Leilão; Recursos; Situação atual.
4. Tabela simples `Bloco | Campo | Resposta | Evidência`, com os nomes do modelo.
5. Pendências para aprofundamento e referências clicáveis.

Preservar os campos originais de primeira/segunda praça e acrescentar a última etapa aplicável quando houver terceira, praça única ou propostas, conforme o desafio.

### PDF 2 — `triagem_preliminar_revisao.pdf`

Somente o grupo de revisão acima do corte. Ficha compacta, com extensão variável conforme as evidências:

- Imóvel, fonte, CNJ quando identificado, objeto, mínimo anunciado e etapa.
- Resumo factual do processo e do crédito até onde houver dados públicos.
- Motivos exatos pelos quais não entrou em Mapeamento.
- Dados comprovados, informações faltantes e divergências.
- Diligências necessárias, fontes a consultar e limitações de acesso.
- Prioridade operacional explicável, baseada na proximidade de resolver os impedimentos, na urgência da data e na disponibilidade de documentos. A aplicação define a prioridade; a IA explica o contexto com evidências.

Caso sem CNJ terá triagem do anúncio e uma pendência explícita de identificação processual. Não apresentar análise de autos que não foram localizados.

### Design

A4, fundo branco, texto preto, fonte legível, títulos discretos, cabeçalho cinza nas tabelas, margens consistentes e páginas numeradas. Repetir cabeçalhos, permitir respostas completas e fontes legíveis, sem cortes arbitrários de texto. Seguir o formato dos anexos, substituindo os cards atuais por tabelas simples. Identificar que o texto foi gerado por IA e aguarda revisão do analista.

Não incluir todos os casos de Revisar no PDF de mapeados. Se um grupo estiver vazio, gerar um relatório curto informando a ausência de casos, sem chamada à IA.

## 8. Operação por um comando

Proposta de entrada principal:

```powershell
.\scripts\executar_pipeline.ps1
```

Preparação inicial documentada, configuração central e diagnóstico de dependências/chaves. O comando executará coleta → enriquecimento → Excel → IA → PDFs → relatório, com progresso por etapa e resumo final.

Configuração proposta: fontes habilitadas, URLs iniciais, modo navegador, mínimo de seleção, recorte de revisão, limites de coleta/processos/documentos, modelo Gemini, limites de IA e diretório de saída. Chaves permanecem no ambiente.

Opções propostas: somente coleta, somente análise de uma execução salva e retomada. Separar execução nova, uso de cache e reprocessamento; registrar qual foi usado.

Sem chave Gemini ou em falha da IA, concluir e preservar o Excel e as evidências. Marcar a análise como pendente e disponibilizar retomada. Não rotular um relatório determinístico como análise IA concluída. Se parte dos casos falhar, os PDFs devem identificar os casos concluídos e os pendentes, sem omissão silenciosa.

Saída proposta:

```text
output/<execucao>/
  mapeamento.xlsx
  analise_preliminar_mapeados.pdf
  triagem_preliminar_revisao.pdf
  relatorio_execucao.md
  manifesto.json
  evidencias/
  dossies/
  analises_ia/
  fila_revisao.csv
```

## 9. Plano de implementação e dependências

| ID | Atividade | Antecessor | Sucessor | Critério de conclusão |
|---|---|---|---|---|
| P01 | Catalogar campos dos modelos, regras e contratos de evidência/IA | — | P02, P04, P05 | Matriz de campos e schemas definidos |
| P02 | Generalizar navegador e implementar busca/paginação Zuk direta | P01 | P03 | Filtro, limites e bloqueios tratados no portal real |
| P03 | Extrair anúncios/documentos Zuk e integrar deduplicação | P02 | P04 | Fonte adicional aparece na execução e no Excel sem duplicatas |
| P04 | Ampliar consultas públicas e montar dossiês por CNJ/bem | P01, P03 | P06 | Campos, fontes, cronologia e limitações rastreáveis |
| P05 | Implementar cliente Gemini, schemas, prompt, cache e limites | P01 | P06 | Integração testável e falhas/custos controlados |
| P06 | Selecionar os dois grupos e executar análises validadas | P04, P05 | P07, P08 | Todos os casos-alvo têm resultado ou pendência explícita |
| P07 | Gerar PDF simples e completo dos mapeados | P06 | P09 | Todos os campos do checklist e evidências presentes |
| P08 | Gerar PDF resumido da revisão acima do corte | P06 | P09 | Recorte correto, motivos e diligências por imóvel |
| P09 | Integrar comando único, configuração, retomada e Excel final | P07, P08 | P10 | Fluxo completo reproduzível e status de cada etapa |
| P10 | Testes, conferência factual/visual e rodada real | P09 | Entrega | Artefatos conferidos e limitações documentadas |

P05 pode avançar junto de P02–P04 após P01. P07 e P08 podem avançar em paralelo após P06.

## 10. Critérios de aceite

- Zuk direta funciona como canal adicional ou registra bloqueio real, sem perder os demais resultados.
- Filtro de descoberta não substitui a validação da última etapa; praça única, terceira praça e posterior incompleta mantêm os comportamentos aprovados.
- Mesmo imóvel não é contado duas vezes entre site/API/Mega; imóveis diferentes do mesmo CNJ permanecem individualizados.
- Excel conserva as abas, decisões e rastreabilidade e é produzido mesmo em falha da IA.
- PDF de mapeados contém somente os bens mapeados e o checklist completo de seus processos.
- PDF de revisão contém somente o grupo definido acima do corte, com motivo de não mapeamento e diligências.
- Nenhum caso-alvo desaparece por erro de API, documento inacessível, CNJ ausente ou limite de orçamento.
- Respostas sem suporte são marcadas/rejeitadas; modelo, prompt, data de referência, consumo e estado ficam registrados.
- Migração, segredo, ausência de dados e informação histórica seguem os termos dos modelos, sem conclusão presumida.
- Conferência factual dos dois exemplos testa distinções como cessão de crédito, débito antes de abatimento, avaliação versus preço anunciado, suspensão histórica e situação posterior à migração; os exemplos não viram dados atuais sem coleta própria.
- Testes cobrem recorte dos PDFs, múltiplos imóveis por CNJ, ausência de CNJ, citações inválidas, instruções dentro de documentos, respostas incompletas, falta de chave, limite de orçamento, retomada e falha parcial de fontes.
- Conferência visual de páginas iniciais e intermediárias de ambos os PDFs confirma tabelas completas, cabeçalhos, links e ausência de cortes/sobreposições.
- O comando final gera os artefatos e informa quantos imóveis foram mapeados, quantos casos foram analisados e quais continuam pendentes. A implementação não garante inventário de 25 elegíveis sem evidência suficiente nas fontes.

## 11. Acesso necessário na implementação

Será necessária uma `GEMINI_API_KEY` válida, configurada localmente, com acesso ao modelo escolhido e créditos disponíveis. A coleta pública Zuk/TJSP não exige pressupor outra API key. Caso o portal apresente controle de acesso, a limitação será apresentada antes de definir alternativa.

Referências técnicas: [Gemini API — quickstart](https://ai.google.dev/gemini-api/docs/quickstart) e [Structured Outputs](https://ai.google.dev/gemini-api/docs/structured-output). A resposta estruturada será acompanhada de validação das evidências e tratamento de recusa, interrupção e erros.
