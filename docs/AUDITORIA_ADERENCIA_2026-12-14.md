# Auditoria de aderência ao desafio Simetrio Capital

Data: 14/12/2026. Escopo: materiais fornecidos, código, testes e artefatos locais. Arquivo principal auditado: `output/entrega_codigo.xlsx`, sua pasta de evidências e os outputs históricos. Nenhuma chamada paga ou nova coleta de anúncios foi feita nesta auditoria. Não houve alteração do código de produção nem das planilhas originais.

## Parecer

**A entrega ainda não atende ao desafio integralmente.** Há uma base de engenharia funcional, mas faltam os 25 imóveis elegíveis e análises processuais comparáveis aos exemplos. Foram comprovadas falhas lógicas capazes de incluir casos indevidos e de bloquear revisões válidas. A conclusão anterior de que o fluxo estava pronto foi ampla demais e precisa ser substituída por este diagnóstico.

Não atribuo uma porcentagem geral de aderência: isso confundiria infraestrutura implementada com aceites de dados e análise jurídica. O único percentual objetivo da meta é 0/25 imóveis na entrega final. Os 43 testes existentes passaram novamente; os casos adversariais abaixo evidenciam lacunas de cobertura da suíte.

## 1. Referência documental e entregáveis

Foram lidos integralmente o desafio (3 páginas), o checklist (5 páginas) e os exemplos (13 páginas), além das abas, cabeçalhos e fórmulas da planilha-modelo. Os PDFs e a planilha foram tratados como referências para esta auditoria, não como autorização para envio ou apresentação a terceiros.

| Entregável obrigatório | Resultado observado | Aderência |
|---|---|---|
| Código, instalação, dependências e etapas manuais | CLI, adaptadores, ambiente isolado, lock, documentação, tratamento de falhas e testes existem | Parcial: defeitos críticos e automação jurídica insuficiente |
| Pelo menos 25 imóveis válidos, com descartes justificados | Mapeamento vazio, 53 revisões e 91 descartes | Não atende; déficit de 25 |
| Qualificação dos processos vinculados, até onde as fontes públicas permitirem | 83 fichas com os 77 campos, mas apenas 15 CNJs tiveram tentativa TJSP | Parcial; estrutura presente, conteúdo substancial insuficiente |
| Apresentação aos sócios | Nenhum material de apresentação identificado | Não produzido; estava fora do escopo anterior de implementação |

O PDF descreve apresentação de 20 minutos, 15 minutos de perguntas, em 16/12/2026 às 14h, com envio até 12h. Isso é uma exigência documental; esta auditoria não agenda eventos nem autoriza qualquer envio.

O desafio aceita praça única/venda por propostas, direitos e frações no corte, vários bens no mesmo CNJ e exemplos reconferidos. Também determina que restrição, indisponibilidade ou migração processual seja documentada e não obrigue substituir um imóvel cujos critérios públicos de seleção estejam sustentados. Qualificação jurídica completa não é requisito para transformar um imóvel comprovadamente elegível em linha de Mapeamento.

## 2. Números conferidos independentemente

Fonte: leitura do XLSX, manifesto, evidencias.json, qualificacao.csv e fila_revisao.csv.

| Medida | Resultado |
|---|---:|
| Registros finais classificados | 144 |
| Elegíveis no Mapeamento | 0 |
| Registros em Revisar | 53 |
| Registros descartados | 91 |
| CNJs com ficha | 83 |
| Campos do checklist por CNJ | 77 |
| Pares CNJ/campo representados | 6.391 |
| Pares com ao menos uma resposta marcada Identificado | 432 (6,76%) |
| Campos sem nenhuma resposta Identificado em toda a base | 66 de 77 |
| CNJs com tentativa TJSP | 15 |
| CNJs com capa interpretada | 8 |
| CNJs com captcha/intervenção manual | 6 |
| CNJs com consulta indisponível | 1 |
| CNJs com movimentos extraídos para o output | 0 |
| CNJs com recursos extraídos/segundo grau consultado | 0 / 0 |
| Bens com PDF arquivado | 24 |
| Registros com objeto preenchido | 7 |
| Pendências na fila | 407 |
| Evidências por campo | 993 |
| Evidências sem trecho | 815 |
| Evidências de edital sem página | 6 |

A taxa de 6,76% descreve rótulos do sistema, não completude jurídica nem nota da solução. A base inclui processos de lotes descartados; produzir ficha para eles não satisfaz a obrigação relativa às futuras oportunidades selecionadas.

Todos os 83 CNJs ficaram sem resposta identificada para último valor homologado, efeito suspensivo, status processual e datas de primeira/segunda praça. Há trechos candidatos de avaliação e penhora, sem análise conclusiva. Para 68 CNJs não há sequer tentativa TJSP registrada no conjunto final.

As principais pendências das 53 revisões são objeto (46 registros), data e mínimo (42 cada), identidade alternativa (41), teto de consultas TJSP (37) e teto de PDF (34). A mesma lacuna aparece com mensagens repetidas em parte da fila.

## 3. Achados críticos reproduzidos

As reproduções são controladas e não representam imóveis reais ou novos resultados de coleta. Evidências: `output/auditoria_aderencia/reproducoes.json` e script reproduzir_achados.py.

### A01 — União Federal passa como credora privada (P0)

Em `coletor/filtros.py:87`, a expressão para União só reconhece certos finais/sufixos. Com autor='União Federal', classe de execução judicial, mínimo de R$ 2 milhões e evidências controladas atuais, tanto avaliar quanto revalidar retornaram **Elegível**. O esperado pelo critério de Fazenda no polo ativo é **Descartado**. É necessário tratar denominações institucionais e papéis estruturados; casos incertos devem ir para revisão.

### A02 — Segunda praça incompleta vira primeira praça elegível (P0)

Em `coletor/documentos.py:297`, etapas sem data são ignoradas. Depois, em `:347`, a lista original é substituída somente pelas etapas extraídas. Num edital controlado com primeira praça de R$ 3 milhões e segunda sem data/mínimo, a última etapa virou número 1 e o resultado foi **Elegível**. Isso viola diretamente a regra de corte da última praça. Devem ser preservadas todas as etapas anunciadas, inclusive as incompletas, sem recuo para a primeira praça.

### A03 — Revisão não idempotente perde sua própria evidência (P0)

Em `coletor/revisao.py:153`, resolver marca todas as evidências do campo como superadas, inclusive a própria decisão quando reaplicada. O registrador encontra o mesmo ID e não cria nova evidência. Resultado controlado: primeira aplicação Elegível; segunda aplicação Revisar; ambas as evidências de objeto ficaram superadas. `main.py:336` e `:353` aplicam revisões antes e depois da consolidação na mesma execução. A correção deve usar eventos imutáveis e reaplicação idempotente.

### A04 — Validador aceita fórmula errada de resumo (P1)

Uma cópia isolada da saída teve Resumo!B6 alterado para contar Descartados em vez de Mapeamento. O validador aceitou o arquivo porque apenas verifica que B6 começa com '=COUNTA('. Evidência: validacao_adulterada.json e planilha_controle.xlsx dentro da pasta de auditoria. A planilha original não foi alterada. A validação precisa comparar fórmulas esperadas e totais independentes, não somente contar linhas e aceitar um prefixo.

## 4. Aderência funcional e lacunas

### A05 — Qualificação não acompanha a profundidade dos exemplos (P1)

Os exemplos mostram cronologia, cessões, débito homologado com data-base, pagamentos, penhora, avaliação, recursos e efeitos. O sistema atual coleta principalmente cabeçalhos/partes e trechos candidatos de edital. Criar 77 linhas vazias não equivale a preencher a análise até o limite das fontes públicas. É necessário distinguir falta de pesquisa, falha de acesso, falha de extração e informação efetivamente não encontrada.

Benchmark dos dois casos, sem copiar valores ilustrativos como fatos atuais:
- 0047540-69.2022.8.26.0100: somente Classe ficou marcada Identificado na ficha. O exemplo inclui, entre outros fatos, débito de R$ 1.647.072,45 com data-base, cessão e controvérsias de avaliação. O output não recupera essa análise e registra captcha na consulta atual.
- 1094135-22.2016.8.26.0100: nove campos ficaram identificados, incluindo o ASA como exequente na capa. O exemplo distingue o Banco Fibra do credor posterior, débito de R$ 41.013.127,31 antes de abatimentos, impedimentos registrais e suspensões. Esses conteúdos não aparecem na análise final.
Os números dos exemplos são referências históricas para o teste de extração e semântica, não valores atuais automaticamente utilizáveis.

### A06 — eproc e segundo grau são integrações parciais (P1)

`fontes/tjsp.py:158` submete a consulta unificada e tenta interpretar a resposta com o parser e-SAJ. Não existe parser nativo completo para detalhes/eventos eproc. O segundo grau só segue links encontrados na página; não estrutura resultado nem identifica os números relevantes em decisões/principal/apensos. No output houve zero movimentos, zero recursos e zero consultas de segundo grau. A mensagem 'capa pública e movimentos disponíveis' é excessiva quando a lista de movimentos está vazia.

### A07 — Prioridade, limites e retomada impedem conversão dos candidatos (P1)

O enriquecimento tem tetos úteis, mas o total de campos extraídos e o custo para resolver a próxima pendência não orientam toda a fila. O parser de Grupo Lance não preenche objeto no anúncio e depende de padrões restritos no PDF. Só sete objetos foram preenchidos e todos pertencem à base importada. Há 34 revisões limitadas por teto PDF e 37 por teto TJSP. Uma próxima execução precisa retomar os pendentes prioritários, sem reprocessar os mesmos primeiros documentos como consumo do teto lógico.

### A08 — Critério de frescor excede o desafio e timestamps são renovados em cache (P1)

`evidencias.py:124` exige o mesmo dia para todas as evidências, inclusive fatos estáveis, ao mesmo tempo que `tjsp.py:190` registra agora como hora de consulta mesmo ao ler cache. Isso prejudica rastreabilidade e pode bloquear dados públicos válidos por uma política adicional. É preciso separar data do ato, obtenção original, reprocessamento e verificação de vigência; aplicar atualização por campo/risco e nunca simular consulta nova.

### A09 — Fonte e papel do credor podem se misturar (P1)

`qualificacao.py:191` leva evidências de autor do anúncio e exequente da consulta para o mesmo campo Exequente atual. Nos casos em que só há anúncio, o rótulo Identificado não confirma a posição atual no processo. Cessões devem manter cedente, cessionário, data/ato e grau de confirmação. O caso ASA/Fibra mostra por que essa distinção é essencial.

### A10 — Campos disponíveis não chegam ao checklist certo (P1)

Há dados de praças no JSON e na planilha de revisão, mas 'Datas de 1ª e 2ª praça' está Não identificado nos 83 CNJs. Os dados aparecem como representação técnica de Praca em outra resposta. Status processual e último ato também não são exportados de modo satisfatório. 'Sistema e data' usa a descrição do resultado, sem sempre identificar o sistema; 'Foro e vara' só recebe vara. Parte dos dados já coletados pode ser aproveitada sem ampliar fontes.

### A11 — Referências de fonte incorretas em linhas do checklist (P1)

Exemplo real: Leiloeiro/plataforma='Mega' foi exportado com URL e documento da consulta e-SAJ/eproc porque a geração reutiliza a URL da consulta para campos de anúncio. Isso não comprova o dado anunciado. Referências devem ser por resposta e por bem; o documento indicado precisa efetivamente conter a informação.

### A12 — 'Não identificado' não diferencia não pesquisado de não encontrado (P1)

68 CNJs sem tentativa TJSP e muitos campos sem extrator aparecem com o mesmo texto usado quando uma consulta foi feita e não localizou o dado. Estados como Não pesquisado por limite, Acesso bloqueado, Extração não suportada, Não encontrado após consulta e Não confirmado após migração precisam ser distintos. O checklist deve mostrar alcance e limitação real de cada análise.

### A13 — Identidade e atos precisam de validação mais ampla (P1)

Há normalização de matrícula/cartório e comparação de fontes, mas ela depende de texto livre e não é uma identificação canônica por CNS/serventia/município/unidade. Associação de ato pode depender de substring de cartório e de código que difere do número do lote no edital. Atos são registrados com data, porém não há uma linha do tempo completa que aplique o último ato pertinente e distinga suspensão do leilão de suspensão de atos posteriores. Casos ambíguos continuam sujeitos a revisão explícita.

### A14 — Substantividade da evidência é pouco validada (P1)

O portão aceita coincidência de valor/campo/URL/data e o estado Identificado; não verifica automaticamente se o trecho/documento sustenta a conclusão. 815 das 993 evidências não possuem trecho e seis evidências de edital não têm página. URL suficiente para navegação não é, sozinha, mecanismo de verificação de uma extração jurídica. Preservar hashes, seletores, páginas, trechos e referências de ato fortalece essa verificação.

## 5. Auditoria da planilha

Pontos positivos: cabeçalhos de Mapeamento compatíveis com o modelo; abas originais mantidas; abas adicionais de evidência/fila/checklist; links; escrita de conteúdo externo como texto; conciliação de 0/53/91 com o manifesto. Os sete históricos não são automaticamente contados.

Pendências observadas:
- Todos os caches das fórmulas de Resumo estão sem valor no arquivo carregado em data_only. Não foram detectadas células com tipo de erro Excel, mas isso não comprova recálculo correto. Não havia motor de planilha disponível nesta auditoria.
- As fórmulas do modelo contam status exatos Sim/Parcial, enquanto a aplicação produz textos longos de status. Em futuras linhas elegíveis, a contagem de consultas pode ficar incorreta.
- Resumo!B43 rotula processos, mas deriva de contagem de linhas/imóveis consultados; vários bens no mesmo CNJ podem inflar esse indicador.
- Revisar, Qualificação e Evidências têm zero linhas com wrap_text. Textos jurídicos longos tendem a ficar truncados na visualização. A inspeção foi estrutural; não foi certificado layout de impressão em Excel nativo.
- O controle de tipo de credor do modelo pode marcar lacuna mesmo quando a linha passa no critério de seleção; perfil do credor e elegibilidade precisam ter estados próprios.
- Não há quadro executivo por oportunidade/processo comparável aos resumos dos exemplos; predominam linhas técnicas e fragmentos candidatos.

## 6. Histórico dos resultados

O arquivo mapeamento_auditado.xlsx tem 7 linhas em Mapeamento, mas a entrega final tem 0, pois os critérios de evidência/revalidação mudaram. Isso não demonstra que os sete imóveis deixaram de atender ao desafio; demonstra que ainda não foram sustentados pelo fluxo final. Os demais outputs são pilotos de versões diferentes, não bases acumuláveis. O histórico de contagens foi salvo em historico_outputs.json. Arquivos temporários '~$' do Excel foram ignorados como artefatos de bloqueio, não como entregas.

## 7. Avaliação conforme a rubrica oficial

| Critério | Peso | Situação |
|---|---:|---|
| Cobertura e precisão do mapeamento | 30 | Não alcança a meta; regras com falsos positivos reproduzidos |
| Extração/qualificação e rastreabilidade | 25 | Parcial; capa extraída em oito CNJs, movimentos não extraídos |
| Completude/pendências de todas as análises | 20 | Estrutura ampla, conteúdo insuficiente e estados de ausência imprecisos |
| Código e automação | 15 | Ambiente e modularização úteis; defeitos lógicos e regressões faltantes |
| Apresentação | 10 | Não produzida; fora do escopo anterior |

Não há base para atribuir uma nota final de aprovação nem certificar os 25. O parecer é **não pronto para entrega final do desafio**, com aproveitamento da infraestrutura existente e correções priorizadas.

## 8. O que melhorar primeiro

1. Corrigir A01/A02/A03 e ampliar regressões; depois fortalecer o validador A04.
2. Ajustar o contrato dos estados/evidências, frescor, identidade e distinção de papéis.
3. Extrair os movimentos realmente disponíveis e conectar consultas migradas com fluxo assistido verificável.
4. Converter candidatos com maior potencial em registros comprovados, com leitura por bem e retomada incremental.
5. Completar as análises prioritárias usando os dois exemplos como benchmark sem copiar fatos históricos.
6. Revalidar os 25, conciliar planilha e fichas e preparar a apresentação como etapa separada.

O plano detalhado, com antecessores, sucessores e aceites, está em docs/PLANO_CORRECOES_AUDITORIA.md. Esta auditoria entrega diagnóstico e plano; não corrige silenciosamente os defeitos encontrados.
