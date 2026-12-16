# API local com MySQL e Redis no Docker

Configuração verificada em 15/12/2026. O MySQL instalado no Windows já ocupa `127.0.0.1:3306`. O Compose local usa **3307** para o MySQL do projeto e **6379** para Redis, sem alterar o serviço MySQL do Windows nem o `.env`.

## Iniciar

Na raiz deste repositório:

```powershell
docker compose --env-file .env -f compose.mysql-local.yml up -d
.\.venv\Scripts\python.exe scripts\run_api_local.py migrate
.\.venv\Scripts\python.exe scripts\run_api_local.py api
```

Em outro terminal, depois que `/health/ready` responder `ready`:

```powershell
.\.venv\Scripts\python.exe scripts\run_api_local.py worker
```

O iniciador altera `DATABASE_URL` **somente na memória do processo** para usar `127.0.0.1:3307`; senha, banco e demais parâmetros continuam vindos do `.env`. Ele aceita apenas URL `mysql+pymysql` com host local. Não imprime credenciais. Use o mesmo iniciador para API, migração e worker para evitar que algum deles acesse por engano o MySQL do Windows na porta 3306.

## Verificar

```powershell
docker compose --env-file .env -f compose.mysql-local.yml ps
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
.\.venv\Scripts\python.exe -m celery -A api.celery_app:celery_app inspect ping
```

Em 15/12/2026, os dois endpoints retornaram `alive` e `ready`; o worker respondeu `pong`. API e worker foram iniciados em segundo plano nesta sessão, com saída em `logs/api-local.*.log` e `logs/worker-local.*.log`. Para reiniciar após fechar os processos ou reiniciar o computador, use os comandos acima em terminais separados.

O frontend também foi iniciado em `http://localhost:5173` com `npm run dev -- --host localhost`. A verificação HTTP retornou 200 e o preflight de CORS da API aceitou `http://localhost:5173`. Sua saída está em `simetrio-front-teste/node_modules/.cache/vite.*.log`.

## Parar

Pare API e worker nos respectivos terminais com Ctrl+C. Para parar os contêineres sem apagar os volumes:

```powershell
docker compose --env-file .env -f compose.mysql-local.yml stop
```

Não use `down -v` se quiser preservar o banco e a fila locais. O agendador Celery Beat não foi iniciado; nenhuma coleta é disparada automaticamente por esta configuração.

## Chaves externas

O funcionamento dos serviços locais **não valida** as credenciais Microsoft, Apify ou Gemini. Para conectar Microsoft e iniciar coletas pelo frontend, configure no backend `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_REDIRECT_URI`, `MICROSOFT_AUTHORITY`, os escopos delegados e `TOKEN_ENCRYPTION_KEY`. `APIFY_API_TOKEN` é usado pela fonte `mega_apify` ativa. Gemini está desabilitado em `pipeline.json`; Gecko e DataJud são opcionais no fluxo atual. Guarde todos esses valores no `.env`/gerenciador de segredos do backend, nunca em `VITE_`.
