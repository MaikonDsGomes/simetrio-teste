# Implementação do plano aprovado

Data: 14/12/2026, referência São Paulo.

## Resultado técnico

O fluxo aprovado foi implementado: ambiente isolado, evidências por campo, rede corrigida, PDF/OCR, enriquecimento público do TJSP, integração com DJEN, revisão auditável, deduplicação, revalidação e exportação com validador. DataJud continua desativado. Os limites das extrações são explícitos; a revisão assistida faz parte do fluxo quando o layout, a ambiguidade ou o acesso impedem confirmação automática.

- 43 testes passaram em ambiente virtual, incluindo PDF e capa pública reais, OCR de imagem e fluxo completo com fonte bloqueada.
- pip check não encontrou incompatibilidades. O aviso requests do Python global não ocorre na .venv.
- Compilação e verificação estática de erros críticos passaram. Ruff foi usado apenas como ferramenta local de formatação; não é dependência de execução.
- DNS respondeu para GeckoAPI, e-SAJ, eproc, DJEN e Grupo Lance no diagnóstico final. Isso confirma resolução do nome, sem prometer disponibilidade futura dos serviços.

## Pilotos executados

O piloto online usou 74 detalhes Grupo Lance, 60 itens GeckoAPI já em cache, 4 pistas DJEN e 7 registros históricos. Processou até 25 PDFs e 15 CNJs distintos no TJSP; nenhuma chamada Gecko nova foi autorizada ou feita. Mega retornou HTTP 403; um host de documentos proibiu o acesso via robots.txt. A abertura pública do e-SAJ funcionou após corrigir o tratamento de robots.txt inexistente. Algumas consultas unificadas não permitiram confirmar o conteúdo e ficaram assistidas.

A consolidação final está em `output/entrega_codigo.xlsx`, com os artefatos em `output/entrega_codigo/`. Resultado: 0 elegíveis revalidados, 53 em revisão, 91 descartados e 83 CNJs com fichas. Uma pista DJEN já associada explicitamente à base foi retirada como publicação duplicada. As fichas dos processos descartados não os tornam oportunidades elegíveis.

O reprocessamento final é offline e registra 3 erros: cache ausente para o catálogo Mega, documento sem cache após proibição da origem e uma consulta TJSP sem resposta completa no cache. Eles não representam três novas falhas DNS ou três novas chamadas aos serviços. Orçamentos/capturas ausentes da Gecko ficam como pendências; a fila conserva os candidatos.

A planilha foi reaberta pelo validador. Contagens, abas, expressões e conteúdo externo seguro foram conferidos. Não foi usado motor Excel/LibreOffice para recalcular caches das fórmulas; a aba Conferência inclui os totais observados e o XLSX solicita recálculo ao abrir.

## Continuação operacional

O déficit para o desafio continua 25 imóveis revalidados. Os próximos passos são conferências reais: integralidade/fração/direitos, calendário e atos vigentes, credor atual e documentos processuais. Os editais com formatos não suportados ou vários bens precisam de associação e revisão por campo. Aumentar limites públicos permite processar o restante dos candidatos; novas chamadas pagas precisam de orçamento explícito. Novas fontes podem ser adicionadas pelo contrato Fonte.

Não há garantia de qualificação jurídica integral automática: autos restritos, captcha, documentos não publicados e layouts não reconhecidos exigem intervenção. A ausência de prova é registrada como lacuna e não como inexistência do fato. Nenhuma mensagem foi enviada a terceiros nem houve publicação da solução.
