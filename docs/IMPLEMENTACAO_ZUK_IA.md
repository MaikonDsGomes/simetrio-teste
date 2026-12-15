> Atualização de 15/12/2026: por solicitação do usuário, o provedor atual é Gemini, via SDK `google-genai`. Configure `GEMINI_API_KEY` e `GEMINI_MODEL`; a integração OpenAI foi removida. Os resultados abaixo registram a rodada anterior, que não fez chamadas a nenhum LLM. Consulte também `MIGRACAO_GEMINI.md`.

# Implementação — Zuk direta, dossiês e análise por IA

Validação em 15/12/2026. SDD: `SDD_ZUK_DIRETO_ANALISE_IA.md`.

## Entrega de código

- Fonte `zuk_site`, mínimo de descoberta R$ 2 milhões, sem teto superior, paginação publicada, isolamento do navegador e registro de bloqueios. A confirmação da última etapa permanece nos filtros existentes.
- Consulta TJSP ampliada para processos relacionados explicitamente vinculados, com limite por processo e total. As partes dos incidentes não substituem automaticamente as do principal. As limitações de e-SAJ/eproc continuam registradas.
- Dossiês por CNJ e imóvel: campos, evidências, anúncios, documentos extraídos, atos públicos e consultas. Sem CNJ, preserva-se triagem individual do lote.
- OpenAI Responses com resposta estruturada, evidências obrigatórias, validação de campos, referências, trechos, valores e identidade do bem. O prompt orienta a distinguir dívida, avaliação, preço, cessão, datas-base, suspensão histórica, migração e situação confirmada. A validação automática não substitui conferência jurídica do significado dos documentos.
- Cache identificado por dossiê/modelo/prompt/schema, orçamento persistente reservado antes das tentativas, limites e retomada. Apenas resultados validados são reutilizados.
- PDF completo dos mapeados e PDF resumido dos revisáveis acima de R$ 2 milhões, incluindo motivos e prioridades. Checklist organizado nos nove blocos do modelo anexo. Dados indisponíveis e N/A são diferenciados.
- Entrada `scripts/executar_pipeline.ps1`, configuração `pipeline.json`, diagnóstico, somente coleta, importação de Excel e retomada. Excel é preservado se a IA falhar; novas colunas e aba registram seu estado. Falhas de fonte tornam a execução parcial.
- Dependências fixadas em `requirements.lock`; preparação em `scripts/preparar.ps1`.

## Verificações e resultados

**112 testes passaram**, incluindo a suíte existente e testes novos de recorte, última etapa incompleta, múltiplos bens/CNJ, falta de CNJ/chave, evidências inválidas, resposta incompleta, limite financeiro, cache/retomada, falha parcial de fonte e separação dos PDFs. `pip check` passou. Lint dos módulos novos e navegador passou.

O conector real Zuk foi executado com uma página e retornou **HTTP 403 em robots.txt**, registrado no manifesto `output/zuk_site_validacao_20261215/manifesto.json`. Não foi possível confirmar o HTML atual dos anúncios nesse acesso; o parser e sua paginação foram testados com HTML de referência. O código não contorna o bloqueio. Gecko permanece como alternativa já existente, com chave e limite configurados explicitamente.

O pipeline foi executado sobre a coleta salva de **14/12/2026**, em `output/pipeline/validacao_sdd_20261215`. Essa rodada é reprocessamento, sem representar coleta nova:

| Item | Resultado |
|---|---:|
| Mapeados preservados no Excel | 15 |
| Revisáveis totais preservados no Excel | 224 |
| Descartados preservados no Excel | 559 |
| Imóveis no PDF de mapeados | 15 |
| Imóveis no PDF de revisão, último mínimo > R$ 2 milhões | 13 |
| Casos únicos nos dois grupos | 27 |
| Análises OpenAI reais | 0 |
| Chamadas/custo OpenAI | 0 / US$ 0 |

Foram conferidas páginas iniciais e intermediárias dos dois relatórios: tabelas, cabeçalhos, quebra de página e links. Representações internas de calendário foram retiradas da apresentação documental.

## O que depende de acesso

O usuário decidiu configurar a chave OpenAI depois. Os dois PDFs estão explicitamente marcados como **análise IA pendente** e contêm somente informações documentais disponíveis. Para executar a análise real atual, configurar `GEMINI_API_KEY`, `GEMINI_MODEL` e preços do modelo em `pipeline.json`; depois retomar a pasta acima. Nenhuma chave é gravada no código ou neste documento.

A coleta pode encontrar captcha, bloqueio, migração e documentos restritos. A aplicação preserva fontes e lacunas; não promete autos integrais nem inventário de 25 imóveis elegíveis. A disponibilidade real da Zuk direta e a validação das respostas do modelo escolhido ainda precisam ser verificadas com os respectivos acessos. Os testes de IA usaram cliente simulado, sem consumo real.

## Executar

```powershell
powershell -File scripts/executar_pipeline.ps1 -Diagnostico
powershell -File scripts/executar_pipeline.ps1
# Após configurar Gemini, reutilizar a coleta já validada:
powershell -File scripts/executar_pipeline.ps1 -Retomar output/pipeline/validacao_sdd_20261215
```

O retorno 2 significa execução parcial; consultar `relatorio_execucao.md`, `pipeline_manifesto.json` e `analises_ia/manifesto_ia.json`.
