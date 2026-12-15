# Gemini como provedor da análise preliminar

Alteração solicitada e implementada em 15/12/2026. O cliente de análise passou a usar exclusivamente o SDK oficial `google-genai`, com `models.generate_content`, saída JSON por schema e validação Pydantic/evidências. A dependência OpenAI foi removida do ambiente e dos arquivos de instalação.

Preservados: seleção dos imóveis, coleta/enriquecimento, Excel, dois PDFs, orçamento, limites de contexto/casos/requisições, evidências obrigatórias e retomada. Os resultados do cache incluem o provedor na identidade; uma resposta antiga da OpenAI não é reutilizada como Gemini. A reserva financeira acumulada da execução é mantida.

## Configuração posterior

```powershell
# Preencha GEMINI_API_KEY e GEMINI_MODEL no .env da raiz do projeto.
powershell -File scripts/executar_pipeline.ps1 -Diagnostico
powershell -File scripts/executar_pipeline.ps1 -Retomar output/pipeline/validacao_sdd_20261215
```

As quatro credenciais do projeto são carregadas automaticamente de `.env`; o arquivo `.env.example` documenta os nomes sem valores secretos. O ambiente do processo tem precedência. O modelo também pode ser definido em `pipeline.json`, campo `ia.modelo`. O campo `ia.provedor` é `gemini`. Não é preciso configurar credenciais OpenAI ou Vertex AI. O cliente usa a Gemini Developer API com a chave indicada explicitamente, sem selecionar automaticamente credenciais antigas de outro provedor.

Antes de executar chamadas, preencher `ia.precos_usd_milhao.entrada` e `.saida` conforme o modelo e a modalidade da conta. Se for uma modalidade gratuita aplicável, ambos podem ser 0; isso não remove cotas do Google nem os limites de requisições locais. A chave não é gravada em configuração, logs ou PDFs. O modelo não recebe ferramentas externas.

O custo observado soma tokens de resposta e de raciocínio como saída. Uma reserva conservadora ocorre antes de cada tentativa; erros e resultados incertos também consomem reserva. Retentativas ocultas do SDK são desativadas (`attempts=1`); a aplicação controla cada nova tentativa. Recusas, `MAX_TOKENS`, JSON inválido e evidências reprovadas ficam pendentes, sem publicação como análise concluída.

Sem chave, a execução continua gerando artefatos documentais identificados como **IA pendente**. Ainda falta validar o modelo escolhido com uma chave real; nenhuma chamada real ao Gemini foi feita nesta migração.

## Verificação

**117 testes passaram**, assim como lint e `pip check`. Os testes usam o SDK real com transporte HTTP simulado: contrato JSON da requisição, endpoint Gemini, resposta estruturada, tokens de raciocínio, cache, orçamento, 429 e interrupção. Também verificam que chave/modelo OpenAI antigos não ativam o Gemini. O diagnóstico confirma Gemini instalado e chave/modelo ainda ausentes. A suíte não consome a API.

Referências: [SDK oficial](https://github.com/googleapis/python-genai), [saídas estruturadas](https://ai.google.dev/gemini-api/docs/structured-output), [preços](https://ai.google.dev/gemini-api/docs/pricing).
