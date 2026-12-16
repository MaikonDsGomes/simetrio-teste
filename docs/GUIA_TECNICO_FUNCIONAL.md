# Guia técnico e funcional

## Coletor de leilões judiciais da Simetrio Capital

**Versão de referência: 15 de dezembro de 2026**

Este guia explica o objetivo do software, o que cada parte faz e como uma execução chega ao usuário. Ele descreve o estado documentado no repositório. Propostas e integrações ainda não validadas aparecem como tais.

## 1. Para que serve

O sistema reúne anúncios de leilões judiciais de imóveis em São Paulo, cruza dados públicos do lote e do processo, aplica critérios de triagem e prepara arquivos para análise da equipe. A regra de preço configurada considera o mínimo da última praça anunciada igual ou superior a R$ 2 milhões.

O produto reduz a procura manual e mantém a trilha que permite conferir cada informação. Os estados Mapeado, Revisar e Descartado têm significados diferentes. Revisar indica que há uma lacuna ou conflito; não significa que a oportunidade foi aprovada. A classificação documental da IA também não aprova investimento nem substitui diligência jurídica.

## 2. Partes da aplicação

### Front-end

O usuário implementou a interface web. As capturas de referência mostram:

- Visão geral com indicadores e execução mais recente.
- Janela Nova coleta, com previsão dos arquivos e opção de receber notificação por e-mail.
- Histórico de execuções, com datas, status, totais e ações.
- Detalhes da execução, divididos em Resumo, Imóveis e Arquivos e entrega.
- Tabelas para Mapeados, Em revisão e Descartados.
- Área Conta Microsoft para gerenciar a conexão usada na entrega.

O código-fonte do front-end não está presente neste repositório. O contrato de integração disponível está na API REST; não inferir detalhes da implementação visual além das capturas e endpoints documentados.

### API e persistência

`api/` contém a API FastAPI, autenticação, rotas, modelos de dados, integração Microsoft e configuração das tarefas. A API persiste usuários, conexões Microsoft, execuções, artefatos, linhas do Excel e auditoria em MySQL via SQLAlchemy e Alembic. Redis e Celery executam o pipeline em segundo plano. A chamada de início retorna HTTP 202 e o usuário consulta o status depois.

As rotas de negócio exigem JWT. A chave `Idempotency-Key` impede que a repetição da mesma solicitação crie uma segunda coleta. A API expõe status de saúde em `/health/live` e `/health/ready`; a documentação interativa fica em `/docs` durante a execução local.

### Coletor e pipeline

`coletor/` contém os adaptadores de fontes, cliente HTTP/cache, modelos de Lote e Praça, filtros, deduplicação, evidências, leitura de PDF/OCR, qualificação e exportação. `coletor/pipeline.py` integra coleta, planilha, dossiês, análise preliminar e relatórios. `pipeline.json` é a configuração operacional padrão.

### Microsoft 365

O usuário conecta sua conta Microsoft pelo fluxo OAuth. Os tokens OAuth são cifrados antes de serem guardados no banco. A aplicação envia os arquivos ao OneDrive e usa Microsoft Graph para compartilhar a pasta com acesso autenticado e, quando solicitado/configurado, enviar e-mail com os links. A política de consentimento e compartilhamento do tenant pode limitar a entrega.

O retorno HTTP 202 do Graph significa que o pedido de e-mail foi aceito pelo serviço; não confirma a entrega final na caixa postal. Há retomada de entrega sem refazer a coleta quando os arquivos locais existem.

### Logs

API, worker, agendador e pipeline gravam logs estruturados JSONL em `logs/AAAA-MM-DD/`, no fuso de São Paulo. `request_id`, `user_id` e `run_id` ajudam a correlacionar uma execução. O logger filtra segredos e dados pessoais/processuais. Logs não são disponibilizados por endpoint e não substituem os artefatos de evidência, que podem conter dados processuais.

## 3. Fluxo manual de ponta a ponta

1. O usuário entra no front-end e inicia uma nova coleta. Pode marcar a notificação por e-mail.
2. O front-end envia uma solicitação autenticada à API. A API valida usuário, parâmetros permitidos e chave de idempotência, grava a execução e retorna o identificador (`run_id`) com status 202.
3. A API envia a tarefa ao Redis/Celery. O worker inicia o pipeline configurado em `pipeline.json`.
4. Os adaptadores consultam as fontes habilitadas, respeitando cache, limites, orçamento, robots.txt e respostas de bloqueio. Falha em uma fonte é registrada e não deve descartar os resultados parciais das demais.
5. O pipeline normaliza anúncios e praças, cruza documentos e publicações disponíveis por referências explícitas, aplica filtros e deduplica por identidade do imóvel.
6. O sistema associa evidências aos campos. Casos com conflito, documento ambíguo ou prova faltante vão para Revisar. Descartes mantêm motivo.
7. O pipeline prepara planilha Excel, PDFs e arquivos de evidência. A API registra os resultados e atualiza status e totais.
8. Se a conexão Microsoft e a configuração de entrega permitirem, os arquivos são carregados ao OneDrive e os destinatários recebem e-mail com links. Falhas de entrega ficam visíveis e podem ser retomadas sem nova coleta.
9. O front-end consulta o histórico e os detalhes da execução: resumo, itens por estado, arquivos, entrega e pendências.

## 4. Execução agendada e incremental

O código e a documentação descrevem uma rotina Celery Beat de segunda a sexta às 07h30, horário `America/Sao_Paulo`. Ela inicia uma coleta configurada e, ao terminar, envia os resultados aos usuários ativos definidos para a entrega. A chave por responsável e data evita duplicar a mesma execução agendada.

O agendamento exige API, worker, banco, Redis e Beat ativos. O repositório não configura automaticamente um serviço do Windows nem publica infraestrutura na nuvem; fechar o terminal que executa o Beat interrompe a agenda local.

**Coleta incremental entre dias ainda é uma proposta documentada**, em `docs/PLANO_FLUXO_INCREMENTAL.md`. O plano define como distinguir item novo, alteração material, ausência de observação e identidade pendente. Não assumir que essas comparações já alimentam a interface ou os relatórios até que a proposta seja implementada e validada.

## 5. Regras e conceitos do domínio

| Conceito | Significado no sistema |
|---|---|
| CNJ | Número do processo judicial. Um processo pode conter vários imóveis; CNJ sozinho não identifica o bem. |
| Lote | Oferta anunciada pelo leiloeiro. Pode representar imóvel inteiro, fração ou direitos. |
| Praça/etapa | Fase de venda com data e mínimo. A decisão de preço usa a última etapa anunciada aplicável. |
| Evidência | Fonte, URL, documento/página, trecho, data e método que sustentam um campo. |
| Mapeado | Registro cujos critérios de seleção foram confirmados pela evidência disponível. |
| Revisar | Registro que precisa de conferência por lacuna, conflito ou identidade incerta. |
| Descartado | Registro fora do escopo, com motivo registrado. |
| Idempotência | Repetição da mesma solicitação não cria uma execução duplicada. |
| Retomada de entrega | Reenvia arquivos existentes sem repetir a coleta. |
| Incremental | Comparação de itens e mudanças com uma base anterior. A regra proposta ainda não é o fluxo ativo. |

## 6. Fontes e enriquecimento

O `pipeline.json` lista as fontes padrão configuradas: Grupo Lance, Mega direta, Mega via Apify, Zuk direta, PublicJud, DJEN, LEJE e D1 Lance. Adaptadores adicionais e integrações opcionais existem no código, como Zuk via GeckoAPI/Apify e Leilão Imóvel; uma integração no código não garante que esteja ativa ou acessível naquela execução.

DJEN e páginas públicas do TJSP podem enriquecer dados por processo, conforme a configuração. Editais e PDFs contribuem dados do bem e do leilão. O sistema deve distinguir dados anunciados de dados confirmados em processo ou edital. Fontes bloqueadas, layout alterado, captcha, documento indisponível e autos restritos ficam registrados como limites da coleta.

## 7. IA documental

O provedor previsto é Gemini, via SDK `google-genai`. A análise recebe dossiês documentais e usa saída JSON estruturada validada por esquema e evidências. A aplicação limita casos, requisições, contexto, saída e custo configurado. Não habilita ferramentas externas para o modelo.

No estado documentado em `pipeline.json`, `ia.habilitada` está falso e `ia.modelo` vazio. A chave Gemini também não é fornecida pelo repositório; `docs/MIGRACAO_GEMINI.md` registra que ainda faltava uma chamada real validada. Sem configuração, a coleta continua e os PDFs ficam marcados como análise pendente. Uma resposta recusada, incompleta ou sem evidência válida permanece pendente.

## 8. Arquivos gerados

Uma execução do pipeline produz uma pasta em `output/pipeline/<execução>/`, com planilha de mapeamento, relatórios PDF, dossiês, análises de IA quando habilitadas, evidências, manifesto e relatório da execução. Pela API, os arquivos previstos são a planilha de imóveis, relatório de coleta e relatório de classificação. A entrega Microsoft usa uma pasta por execução, com data/hora de São Paulo e identificador.

## 9. Segurança e limites operacionais

- Segredos ficam no `.env` local ou secret manager. Versione apenas `.env.example`.
- Tokens Microsoft são cifrados no banco. Senhas e refresh tokens têm tratamento próprio na API.
- O logging remove tokens, senha, e-mail, IP, CNJ, partes, documentos, prompts e respostas da IA.
- MySQL e Redis devem permanecer privados. HTTPS, backup, retenção, monitoramento e política de expurgo precisam ser definidos antes de exposição pública.
- O histórico do banco não tem política automática de expurgo documentada.
- A rotina não promete cobertura total dos portais ou de documentos processuais; ausência de prova é lacuna, não prova de inexistência.
- O ambiente atual não equivale a operação 24/7 em nuvem. A agenda local depende dos processos e da máquina ligados.

## 10. Preparar e executar localmente

1. Preparar o ambiente: `powershell -File scripts/preparar.ps1`.
2. Criar/preencher `.env` a partir de `.env.example`, sem compartilhar credenciais.
3. Subir MySQL e Redis com Docker Compose conforme `docs/API_REST.md`.
4. Aplicar migrações Alembic.
5. Iniciar API e worker em processos separados. Para ativar o agendamento local, iniciar também Celery Beat.
6. Abrir `http://127.0.0.1:8000/docs` para consultar a API local.
7. Para o pipeline sem API: `powershell -File scripts/executar_pipeline.ps1`.

Faça o diagnóstico com `powershell -File scripts/executar_pipeline.ps1 -Diagnostico`. O comando verifica presença de dependências e credenciais sem revelar valores ou consumir APIs.

## 11. Mapa do repositório

- `api/`: aplicação web, autenticação, banco, rotas, Microsoft, scheduler, worker e migrações.
- `coletor/`: pipeline, fontes, HTTP/cache, filtros, modelos, evidências, documentos, deduplicação e IA.
- `scripts/`: preparação, inicialização local, execução, diagnóstico e geração de entregáveis.
- `tests/`: testes de contrato, regressão, integrações simuladas e fixtures locais.
- `docs/`: especificações, auditorias, planos, guias da API, logs, revisão e Gemini.
- `pipeline.json`: fontes e limites efetivos do pipeline.
- `compose.api.yml`: dependências locais da API.
- `output/`, `cache/`, `logs/`: resultados e dados operacionais; não devem ser tratados como código ou fonte de verdade do software.

