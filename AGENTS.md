# Contexto do projeto para agentes de IA

Leia este arquivo antes de alterar o projeto. Para a visão funcional completa, leia `docs/GUIA_TECNICO_FUNCIONAL.md`.

## Objetivo

Origina e organiza oportunidades de imóveis em leilões judiciais no Estado de São Paulo. O escopo configurado busca mínimo da última praça igual ou superior a R$ 2 milhões. A aplicação separa Mapeados, Revisar e Descartados e preserva evidências por campo. Ela apoia triagem; não substitui diligência jurídica nem decide investimento.

## Estado e limites que não devem ser confundidos

- O pipeline Python e a API REST estão neste repositório. O front-end foi construído pelo usuário e suas telas aparecem nas capturas fornecidas, mas o código da interface não está versionado aqui. As telas mostram Visão geral, Nova coleta, Execuções, detalhes (Resumo, Imóveis, Arquivos e entrega) e Conta Microsoft.
- A API usa JWT, MySQL/Alembic, Redis/Celery e integração Microsoft Graph/OneDrive/e-mail. A execução de negócio roda em worker assíncrono.
- O agendador está descrito para dias úteis às 07h30, fuso America/Sao_Paulo. Depende de API, worker, Redis, banco e Celery Beat ativos. Não há configuração automática como serviço Windows nem infraestrutura pública pronta.
- A comparação incremental de novas descobertas e alterações entre coletas está descrita em `docs/PLANO_FLUXO_INCREMENTAL.md` como proposta. Não a descreva como implementada sem confirmar alteração de código e testes.
- Gemini é o provedor previsto para a análise documental. `pipeline.json` está com IA desabilitada, modelo vazio e sem chamada real validada conforme `docs/MIGRACAO_GEMINI.md`. IA não pode promover imóvel nem substituir os critérios/evidências.
- `.env` contém segredos. Nunca leia, mostre, registre em logs, copie para documentos ou versione seus valores. Use `.env.example` para nomes de variáveis.

## Mapa rápido

- `coletor/`: coleta, normalização, filtros, evidências, deduplicação, PDFs e pipeline.
- `coletor/fontes/`: adaptadores de portais, publicações, entradas e APIs.
- `coletor/ia/`: dossiês, chamada Gemini, validação de saída e análise documental.
- `api/`: FastAPI, autenticação, persistência, filas, Microsoft Graph, agendamento e logs.
- `docs/API_REST.md`, `docs/LOGS.md`: referência operacional atual da API e observabilidade.
- `pipeline.json`: fontes, limites, custo e configuração efetiva do pipeline.
- `tests/`: testes automatizados e fixtures locais.
- `output/`, `cache/`, `logs/`: artefatos e dados operacionais; não são código-fonte nem evidência de disponibilidade atual de anúncios.

## Regras de domínio

1. Elegibilidade usa mínimo explícito da última etapa anunciada aplicável; não inferir a partir de avaliação, primeira praça ou lance atual.
2. CNJ identifica processo, não necessariamente um imóvel. Preserve vários bens no mesmo processo.
3. Distinguir execução fiscal de execução de título extrajudicial; o nome semelhante não determina exclusão.
4. Evidência ausente, conflito, captcha, autos restritos ou layout não reconhecido viram pendência/revisão, não confirmação negativa.
5. Reprocessar cache não torna a evidência recente. Preserve data e fuso America/Sao_Paulo.
6. Respeite robots.txt, bloqueios, limites e orçamentos de cada fonte. Não contorne login, captcha ou HTTP 403/429.

## Fluxo e interfaces

Manual: front-end solicita coleta à API com autenticação e idempotência; API grava a execução e agenda tarefa; worker executa pipeline; API atualiza status/itens/artefatos; front-end consulta histórico e detalhes. Microsoft pode enviar planilha/PDF ao OneDrive e e-mail conforme conexão, destinatários e solicitação da execução. A rotina agendada cria uma execução em dias úteis e notifica usuários ativos segundo configuração.

Endpoints e payloads devem ser conferidos em `docs/API_REST.md` e no código de `api/routers/`. Não invente rotas ou estados da interface.

## Comandos locais

Preparar: `powershell -File scripts/preparar.ps1`

Levantar dependências da API: `docker compose --env-file .env -f compose.api.yml up -d`

Migrar banco: `\.venv\Scripts\alembic.exe upgrade head`

Iniciar API, worker e scheduler: `scripts/iniciar_api.ps1`, `scripts/iniciar_worker.ps1`, `scripts/iniciar_agendador.ps1` em processos separados.

Pipeline unificado: `powershell -File scripts/executar_pipeline.ps1`.

Antes de fazer alterações, verifique instruções locais adicionais. Preserve saídas existentes e use nova pasta/arquivo para uma nova execução. Quando os critérios de negócio mudarem, atualize documentação e testes de regressão relevantes.

