# Plano de ação — seleção automática de 25 imóveis

## Objetivo e limite verificável

Uma execução do pipeline deve descobrir ofertas públicas, enriquecer cada candidato, aplicar os filtros do desafio, deduplicar por imóvel e entregar automaticamente ao menos 25 bens comprovadamente elegíveis e as fichas dos respectivos processos. Se as fontes disponíveis não trouxerem 25 bens comprováveis, o programa deve registrar o total real, a cobertura percorrida e os impedimentos. O número 25 é uma meta de busca, nunca uma regra para promover candidatos sem prova.

Em 15/12/2026, a execução `output/pipeline/captcha_completo_20261215` retornou 13 imóveis elegíveis, 164 em revisão e 437 descartados. O fluxo atual processa páginas, documentos, TJSP e IA sob tetos fixos. Essa arquitetura pode gastar os limites com candidatos fracos e encerrar antes de resolver os mais promissores. O histórico de cada execução também fica isolado em sua própria pasta.

## Implementação em ordem

| Prioridade | Mudança no produto | Critério de aceite |
|---|---|---|
| P0 — segurança da seleção | Corrigir os testes do autor genérico e da divergência de objeto. Separar identidade do imóvel, extensão do direito ofertado e descrição textual. Exigir prova específica do polo ativo e preservar o último estágio anunciado, inclusive incompleto. | Testes de regressão passam. Nenhuma inclusão ocorre com polo ativo, objeto, valor ou data decisivos sem evidência. |
| P0 — descoberta até a meta | Trocar a única rodada com limites estáticos por ciclos de descoberta e enriquecimento. Buscar novos anúncios nas fontes acessíveis, paginar até exaustão real ou orçamento, incluir editais do DJEN e recuperar candidatos de execuções anteriores para revalidá-los. Medir imóveis novos por fonte e continuar enquanto houver progresso e limite disponível. | Uma execução pode ultrapassar os atuais recortes de 25 páginas, 150 PDFs e 80 consultas quando necessário e configurado. O relatório informa páginas, candidatos e imóveis únicos por fonte. |
| P0 — priorização por pendência | Persistir candidatos, evidências, tentativas, versão do anúncio e próximo passo em banco local. Ordenar por potencial de chegar à seleção, considerando mínimo da última etapa, data futura, CNJ, identidade do bem e quantidade de lacunas decisivas. Deduplicar antes de baixar PDF ou consultar TJSP. Reprocessar somente casos novos, alterados ou pendentes com nova fonte disponível. | Uma retomada usa o trabalho anterior e aplica os limites restantes a candidatos ainda não resolvidos. O mesmo documento e CNJ não consomem orçamento repetido. |
| P0 — extração de editais | Interpretar cada bem e cada praça separadamente. Relacionar lote, matrícula/cartório, fração ou direito ofertado, CNJ, datas, valores e status ao trecho e à página do documento. Quando anúncio e edital divergem, comparar os mesmos campos sem tratar descrições diferentes como conflito automático. | Os lotes 29181 e 28161 são classificados pelo objeto efetivamente ofertado, com explicação rastreável, seja qual for o resultado. O teste de triangulação volta a passar sem associação indevida entre bens do mesmo processo. |
| P1 — consultas judiciais | Consultar automaticamente o CNJ no sistema público indicado pela consulta unificada, incluindo e-SAJ/eproc e segundo grau quando houver vínculo. Registrar estado, data da tentativa, últimos atos e limitações. Buscar DJEN e edital como fontes complementares. Aplicar espera e tentativas limitadas a falhas transitórias, sem contornar CAPTCHA ou bloqueio. | Toda ficha dos bens elegíveis mostra o sistema consultado, a última informação pública encontrada e o motivo específico de campos pendentes. |
| P1 — qualificação completa | Montar a ficha por CNJ a partir das evidências por campo. Extrair débito com data-base, penhora, avaliação e ato, sem converter valor anunciado em decisão judicial. Executar IA em lotes pequenos só para síntese e preenchimento assistido por citações, validar as referências e continuar os demais casos se a API falhar. | Todos os processos selecionados têm checklist gerado. Um erro de IA não deixa a ficha sem os fatos documentais já capturados. O caso J132104 recupera o débito e a penhora mencionados no anúncio com sua qualificação correta. |
| P1 — apresentação reproduzível | Gerar os números e exemplos dos slides a partir do manifesto da mesma execução entregue. | Planilha, PDFs, manifesto e slides mostram os mesmos imóveis e o mesmo horário de referência. |

## Controle automático de execução

1. Iniciar com um alvo configurável de 25 imóveis únicos e um orçamento explícito por canal pago, PDFs e consultas. Verificar credenciais e disponibilidade das fontes antes da coleta.
2. Rodar ciclos de descoberta, deduplicação, enriquecimento e classificação. Atingir 25 inicia uma rodada final de revalidação de todos os selecionados. Se algum cair, continuar a busca.
3. Parar quando houver 25 imóveis revalidados, quando todas as fontes estiverem esgotadas ou quando os limites configurados forem atingidos. Registrar qual condição encerrou a execução e quantos candidatos ficaram pendentes por causa dela.
4. Gerar Excel, fichas, evidências e relatório de execução com as mesmas contagens. Falha de um canal ou da IA fica isolada e pode ser retomada automaticamente sem refazer trabalho válido.

## Verificações que determinam a entrega

- Rodar os testes e o validador da planilha. Adicionar regressões para dois bens no mesmo CNJ, mesmo bem em duas plataformas, última praça incompleta, venda de fração, status suspenso e ausência de polo ativo confirmado.
- Reprocessar a captura de 15/12 antes de novas chamadas pagas. Conferir se as correções mudam os 13 elegíveis e quantos dos 164 em revisão são resolvidos apenas com dados já coletados.
- Fazer uma execução online integral com orçamento registrado. A meta é ao menos 25 bens únicos, cada um com evidência de SP, TJSP, execução/cumprimento, objeto, mínimo da última etapa, data futura e exclusões verificadas.
- Comparar uma amostra dos resultados com os documentos de origem para medir falsos positivos. Examinar separadamente os casos promovidos automaticamente após correção de parser. Entregar o total apurado e os limites reais se a meta não for alcançada.

As consultas públicas oficiais para o enriquecimento processual estão documentadas na [consulta unificada do TJSP](https://www.tjsp.jus.br/eproc/Duvidas/Duvida?id=12&pagina=1) e no [portal e-SAJ](https://esaj.tjsp.jus.br/esaj/?servico=190090).
