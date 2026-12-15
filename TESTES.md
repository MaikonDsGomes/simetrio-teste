# Testes e execução

Última atualização: 14/12/2026.

## Verificações locais

Comando: `python -m pytest -q`

Resultado mais recente: 18 testes aprovados. Os testes cobrem filtros e limite de preço, CNJ, deduplicação, planilha-modelo, cache/autenticação simulada da GeckoAPI, mapeamento de respostas PLP/PDP e consulta/enriquecimento/cache DataJud. Nenhum teste unitário faz chamadas pagas.

O ambiente emite um `RequestsDependencyWarning` por incompatibilidade entre versões instaladas de urllib3/chardet/charset_normalizer. Os testes concluem normalmente.

## Verificação de DNS e endpoint

Os hosts `api.geckoapi.com.br` e `api-publica.datajud.cnj.jus.br` resolveram por DNS no teste com rede habilitada. POSTs vazios e sem autenticação receberam HTTP 401 de ambos os endpoints. Isso confirma conectividade DNS/HTTPS e que os serviços respondem.

Esta verificação não usou credenciais nem consumiu créditos. O teste de DNS anterior, dentro do processo isolado do coletor, falhou porque o sandbox restringia a resolução. A aplicação não deve ser executada nesse modo restrito quando precisar de rede.

## Coleta real GeckoAPI PLP já executada

Uma execução autenticada anterior coletou 35 itens da Zuk, usando respostas de duas páginas (a primeira página foi reutilizada do cache; a segunda exigiu uma nova chamada). A PLP informou 158 resultados. A triagem registrou 32 descartes por lance abaixo do corte e 3 lotes em revisão acima do corte, sem erros de coleta. Não houve chamadas PDP nessa execução.

A planilha resultante está em `output/piloto_zuk_35.xlsx`. Ela foi usada como base observada da PLP, não como qualificação processual completa.

## Piloto integrado PDP + DataJud

Comando: `python -m coletor.main --fonte zuk --zuk-api --zuk-pdp --datajud --limite 35 --saida output/qualificacao_zuk.xlsx`.

Resultado: 35 lotes lidos; 0 elegíveis, 1 em revisão, 34 descartados e 2 erros. A PLP foi servida do cache. Um PDP real foi concluído e retornou CNJ, URL do e-SAJ, matrícula/CRI, ocupação, condições de venda, descrição e link de edital. O limite continuou sendo a última praça: o único imóvel acima de R$ 2 milhões permaneceu em revisão porque classe/exequente não puderam ser confirmados. Os demais ficaram abaixo do corte.

DataJud respondeu HTTP 401 à chave configurada; nenhum metadado foi incorporado. A página oficial publica uma chave pública rotativa diferente da fornecida neste teste. O edital estava listado na resposta PDP, mas o download foi bloqueado pelo `robots.txt` do host de documentos; o link foi preservado na planilha. Os dois problemas explicam os 2 erros registrados. O teste usou uma chamada PDP (estimativa de 1 crédito) e não fez consultas PDP adicionais.

O [Termo de Uso oficial do DataJud](https://datajud-wiki.cnj.jus.br/api-publica/termo-uso/) limita o uso a fins não comerciais e veda exploração comercial dos dados. Como o produto pretendido apoia originação de investimentos, não utilizar a API em operação comercial sem validação/autorização jurídica.

## O que ainda não foi validado ao vivo

- Cobertura de vários lotes PDP e verificação campo a campo de documentos reais; um único PDP foi observado ao vivo.
- Consulta DataJud válida: a tentativa autenticada retornou 401, aparentemente porque a chave pública fornecida estava desatualizada. O adaptador e cache estão cobertos por fixtures simuladas, mas a consulta comercial também está sujeita à restrição do termo.
- Extração jurídica estruturada dos PDFs de edital, laudo ou matrícula; os links públicos são preservados e o download depende de acesso permitido pela fonte.
- Consulta automatizada às partes e peças em e-SAJ/eproc. A planilha aponta para a consulta oficial do TJSP, mas a checagem de exequente/autor e conteúdo dos autos continua manual. Segredo de justiça e restrições de acesso permanecem sem contorno.
- Auditoria de amostras de cada fonte e meta de 25 oportunidades qualificadas.

Para o piloto conjunto, configure uma chave GeckoAPI nova em `GECKO_API_KEY` e a chave pública oficial do DataJud em `DATAJUD_API_KEY`; então rode:

```powershell
python -m coletor.main --fonte zuk --zuk-api --zuk-pdp --datajud --limite 35 --saida output/qualificacao_zuk.xlsx
```

PDP pode consumir créditos por lote; DataJud é uma API pública e não usa a conta GeckoAPI. Nenhuma chave deve ser colada no chat ou salva no repositório.

## Auditoria de 14/12/2026

- 21 testes aprovados, incluindo isolamento de HTTP 403, desativação de fonte, importação CSV, preenchimento via DJEN e exportação na mesma execução.
- DJEN retornou HTTP 200 sem credencial na busca de editais por texto e na busca exata por CNJ. O enriquecimento consultou sete lotes por CNJ. A descoberta mais ampla localizou um edital de Campinas reconferido na Zuk e cinco publicações que ficaram fora do escopo.
- Mega e Zuk diretos retornaram HTTP 403. O programa continuou até gerar a saída, registrando os dois erros em Execução.
- As seis páginas de lote foram reconferidas por pesquisa web. O CSV registra o link e a data, e a revisão por CNJ registra atos públicos selecionados. Nenhuma consulta GeckoAPI paga foi feita nesta execução.
- Resultado de output/mapeamento_auditado.xlsx: 7 elegíveis, 0 em revisão, 5 publicações descartadas e 2 falhas nos canais diretos. Faltam 18 imóveis para a meta.

## Execução do SDD de ampliação — 14/12/2026

Baseline: 21 testes aprovados antes das alterações. Resultado final: 26 testes aprovados (1 aviso de dependências requests). O histórico e os outputs anteriores foram preservados.

Sondagens públicas reais, via ClienteHTTP com robots.txt:
- Grupo Lance: catálogo e páginas de lote recebidos; novo adaptador exercitado de ponta a ponta. Paginação configurada até 6 páginas, 74 lotes de SP lidos. Preços de cards relacionados são ignorados. O parser ainda não confirma última praça, classe, matrícula/CRI e objeto a partir de todos os editais; esses dados ficam em revisão. Parser tem teste sintético e foi observado em HTML real arquivado no cache.
- Sodré Santoro: HTTP 403; não foi criado adaptador para contornar o bloqueio.
- Biasi: homepage recebida, sondagem apenas; sem cobertura de parser/paginação.
- Mega e Zuk diretos: HTTP 403. Revalidação dos sete históricos indisponível pelo mesmo canal.
- DJEN: 4 pistas descobertas em até 8 páginas; enriquecimento por CNJ aplicado a 79 registros no piloto público. Publicações não são automaticamente associadas a um imóvel pelo CNJ.
- e-SAJ primeiro grau: sete tentativas documentadas em output/consultas_tjsp_sdd.json. robots.txt respondeu 404 e o cliente atual falha fechado; não foi possível ler o conteúdo dos processos. eproc também respondeu 404 para robots.txt. Isso é limitação da política de acesso do cliente, não confirmação de indisponibilidade dos autos. Nenhum login ou contorno foi usado. Segundo grau permanece pendente porque não foram identificados de forma segura os recursos relevantes na consulta atual.

Piloto público: output/ampliacao_sdd.xlsx — 0 elegíveis revalidados, 56 em revisão, 28 descartados, 9 erros. 74 Grupo Lance + 4 DJEN + 7 importados; uma publicação reconferida na base foi retirada da contagem duplicada.

Consolidação reproduzível offline: output/ampliacao_final_sdd.xlsx — 0 elegíveis, 58 em revisão, 86 descartados, 11 erros. Acrescentou 60 itens PLP de duas páginas Gecko em cache; a página 3 e um PDP não estavam no cache e as respostas parciais foram preservadas. ZERO chamadas pagas novas, ZERO consultas DataJud. Os erros do reprocessamento incluem cache ausente, portanto não devem ser interpretados como novas falhas de rede ao vivo.

A planilha foi reaberta e as abas, contagens e fórmula de contagem do Resumo conferidas. Não há motor de Excel para validar recálculo dos caches de todas as fórmulas; o arquivo solicita recálculo ao abrir. A entrega final é PARCIAL: déficit de 25 revalidados. Os sete históricos não entram até a conferência atual campo a campo. Fila de revisão e evidências estão na pasta do mesmo nome da planilha. Fichas por CNJ abrangem os campos extraídos do checklist PDF e preservam as lacunas, sem chamar dados históricos de consulta atual.

Pendências: extrair e validar editais dos candidatos Grupo Lance; confirmar calendário e objeto, matrícula/CRI, natureza e polos; realizar consultas públicas TJSP assistidas quando o cliente falhar fechado; revalidar os sete históricos; qualificar os demais processos. Não foi atingido o aceite P2 de pelo menos 25 imóveis.

## Plano aprovado: verificação final em 14/12/2026

- Ambiente .venv criado; dependências pinadas em requirements.lock; pip check OK, sem o aviso requests anterior.
- 43 testes aprovados em `.venv\Scripts\python.exe -m pytest -q`.
- OCR real de PDF escaneado validado com os dados por/eng locais. Extrações OCR são candidatas e exigem revisão antes de afetar os critérios.
- Fixtures de edital e capa pública e-SAJ com origem documentada em tests/fixtures/ORIGEM.md.
- HTTP 404/410 de robots.txt é tratado como ausência de política; 403/429 e falhas 5xx mantêm bloqueio. Consulta real e-SAJ retornou classe, vara, juiz e partes de um CNJ inicial.
- Piloto online em output/implementacao_aprovada.xlsx: 145 registros de entrada, teto de 25 PDFs, 15 CNJs TJSP, zero novas chamadas Gecko. A classificação desta saída é histórica e precede as últimas correções; usar a consolidação final.
- Reprocessamento final em output/entrega_codigo.xlsx: 0 elegíveis, 53 revisões, 91 descartes, 83 fichas CNJ. Uma pista duplicada foi retirada por vínculo explícito. Os 3 erros finais são limitações de cache/enriquecimento descritas no relatório, não novos erros DNS.
- `python -m coletor.validar_saida output/entrega_codigo.xlsx` reabriu e validou os artefatos e as contagens. Recálculo dos caches de fórmulas permanece dependente de Excel/LibreOffice.
- Ruff format e verificação E9/F63/F7/F82 passaram; compileall passou.
- Diagnóstico DNS com rede habilitada, sem chaves, em output/diagnostico_final.json. Todos os cinco hosts consultados resolveram.

A entrega de dados continua PARCIAL: zero imóveis contados sob as novas exigências de evidência e revalidação, déficit de 25. As funcionalidades de revisão, novas fontes e enriquecimento permitem continuar sem perder os dados coletados. Veja docs/IMPLEMENTACAO.md e docs/MATRIZ_REQUISITOS.md.

## Correções dos achados críticos — 14/12/2026

- Regressões da auditoria demonstraram 11 falhas antes das alterações.
- Suíte final: 61 testes aprovados; verificação estática E9/F63/F7/F82 aprovada.
- União Federal passa a ser descartada; segunda praça incompleta permanece pendente; reaplicar revisões preserva evidência identificada; fórmulas adulteradas do resumo são rejeitadas.
- Foram testadas também etapa posterior omitida no edital, múltiplas revisões sucessivas, múltiplos autores e alteração da fórmula de soma.
- Reproduções pós-correção: output/auditoria_pos_correcao/. Baseline da auditoria preservado.
- Nova saída offline output/correcoes_criticas.xlsx: 0 elegíveis, 53 em revisão e 91 descartados; validador reforçado passou. Zero chamadas pagas novas.
- Detalhes e limites: docs/CORRECOES_CRITICAS_AUDITORIA.md.
