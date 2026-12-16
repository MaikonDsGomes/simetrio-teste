# Instalação local do Simetrio

Guia para Windows 10/11 com PowerShell. Instale primeiro o backend. Escolha entre executar o coletor direto, operar pela API ou adicionar o painel. Os comandos pressupõem que os dois projetos foram copiados para `C:\projetos`.

## 1. Escolha o modo

- **Coletor direto** — Python gera arquivos locais. Não exige front, MySQL, Redis ou conexão Microsoft. Não oferece login, histórico da API nem envio automático pelo worker.
- **API sem front** — API, MySQL, Redis e worker. Use `/docs` para operar. A execução pela API exige usuário e conta Microsoft conectada, inclusive quando a notificação por e-mail está desativada.
- **API com front** — mesmo backend da API mais o painel React. É opcional instalar Node.js neste caso.

## 2. Preparar o computador

Instale Python 3.11 ou 3.12 de 64 bits e habilite a opção de adicionar ao PATH. Para API, instale Docker Desktop com WSL 2 e inicie-o. Para o painel, instale Node.js 20.19 ou superior na série 20, ou 22.12 ou superior, com npm. Instale Git para baixar os repositórios do GitHub.

Abra PowerShell e confira as ferramentas do modo escolhido.

```powershell
python --version
git --version
docker --version
docker compose version
node --version
npm --version
```

As portas 8000, 3307 e 6379 são usadas pela API e suas dependências no fluxo abaixo. O painel usa 5173. Se alguma estiver ocupada, resolva o conflito antes de iniciar. A porta 3306 pode continuar ocupada por outro MySQL.

## Baixar os projetos do GitHub

No PowerShell, crie a pasta de trabalho e baixe o backend. Se o repositório for privado, entre no GitHub com uma conta que tenha acesso quando o Git solicitar autenticação.

```powershell
New-Item -ItemType Directory -Force C:\projetos | Out-Null
Set-Location C:\projetos
git clone https://github.com/MaikonDsGomes/simetrio-teste.git simetrio-teste-tecnico
```

Para instalar também o painel, baixe o frontend.

```powershell
Set-Location C:\projetos
git clone https://github.com/MaikonDsGomes/simetrio-front-teste.git simetrio-front-teste
```

Se as pastas já existirem, confira as alterações locais com `git status` dentro de cada projeto. Para atualizar uma cópia existente e limpa, execute `git pull --ff-only` na pasta correspondente. Os arquivos `.env` e `.env.local` são criados na máquina durante a configuração.

## 3. Instalar o backend

```powershell
Set-Location C:\projetos\simetrio-teste-tecnico
powershell -File scripts\preparar.ps1
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

O preparo cria `.venv` e instala as dependências Python. Se o PowerShell bloquear scripts, execute `powershell -ExecutionPolicy Bypass -File scripts\preparar.ps1` apenas para esse processo, conforme a política da organização. Para OCR opcional, execute o comando abaixo. Ele baixa dados de idioma.

```powershell
.\.venv\Scripts\python.exe scripts\instalar_ocr.py
```

Edite `.env` em um editor local. Nunca envie esse arquivo ao Git ou ao chat. Para o coletor direto, configure as chaves das fontes desejadas na seção seguinte e vá ao passo 5. Para a API, inicialize os segredos locais antes de iniciar os serviços.

```powershell
.\.venv\Scripts\python.exe scripts\gerar_segredos_api.py
```

O gerador preenche valores vazios ou com `CHANGE_ME` para MySQL, JWT, logs e criptografia. Em instalação existente ele preserva valores preenchidos. Confira no editor que a URL `DATABASE_URL` usa o mesmo usuário, senha e banco do MySQL. O iniciador local usa a porta 3307 em memória.

## 4. Configurar integrações

- `APIFY_API_TOKEN` habilita a fonte Mega via Apify quando configurada no pipeline. Verifique limites e custos em `pipeline.json`.
- `GEMINI_API_KEY` e `GEMINI_MODEL` são opcionais. A IA está desabilitada por padrão em `pipeline.json`; ativá-la exige modelo válido, orçamento e revisão da configuração.
- `GECKO_API_KEY` e `DATAJUD_API_KEY` são opcionais para integrações específicas. Uma chave sozinha não ativa uma fonte.
- Para a API, configure `MICROSOFT_CLIENT_ID`, `MICROSOFT_CLIENT_SECRET`, `MICROSOFT_AUTHORITY=common`, `MICROSOFT_REDIRECT_URI=http://localhost:8000/api/v1/microsoft/callback` e `MICROSOFT_GRAPH_SCOPES=openid,profile,offline_access,User.Read,Files.ReadWrite,Mail.Send`.

No Microsoft Entra, registre um aplicativo que aceite o tipo de conta desejado. Em Authentication, adicione o URI acima como plataforma Web, com correspondência exata. Em Certificates & secrets, crie um segredo e copie o **valor** para o `.env` do backend. Em API permissions, configure as permissões delegadas indicadas nos escopos. O usuário precisa consentir e ter OneDrive disponível. Políticas da organização podem exigir consentimento administrativo.

O endereço Gmail pode ser destinatário. Para conectar Microsoft, ele precisa estar associado a uma conta Microsoft válida. Envio pelo Graph pode ser filtrado como spam. Nunca coloque segredos em variáveis `VITE_`.

## 5. Executar o coletor sem API

Na pasta do backend, confira a configuração das fontes em `pipeline.json`. Respeite os limites e bloqueios das fontes. A execução pode demorar dezenas de minutos e gerar custos nas integrações pagas.

```powershell
powershell -File scripts\executar_pipeline.ps1 -Diagnostico
powershell -File scripts\executar_pipeline.ps1
```

O diagnóstico verifica presença de configuração sem consumir as APIs. Os resultados ficam em `output\pipeline` em uma pasta de execução, com Excel, PDFs, manifesto e evidências. Código de saída 2 indica resultado parcial. Consulte `relatorio_execucao.md` e as pendências. A coleta direta não envia e-mail automaticamente.

## 6. Subir a API sem interface

Com Docker Desktop aberto, execute na pasta do backend. Use somente este arquivo Compose para evitar conflito com o MySQL do Windows.

```powershell
docker compose --env-file .env -f compose.mysql-local.yml up -d
docker compose --env-file .env -f compose.mysql-local.yml ps
.\.venv\Scripts\python.exe scripts\run_api_local.py migrate
.\.venv\Scripts\python.exe scripts\run_api_local.py api
```

Mantenha o terminal da API aberto. Em outro PowerShell, inicie o worker.

```powershell
Set-Location C:\projetos\simetrio-teste-tecnico
.\.venv\Scripts\python.exe scripts\run_api_local.py worker
```

Confira a prontidão em um terceiro terminal.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health/live
Invoke-RestMethod http://127.0.0.1:8000/health/ready
Start-Process http://localhost:8000/docs
```

## 7. Operar pela documentação da API

Em `/docs`, use `POST /api/v1/auth/register` com `email` e `password` para criar conta, se o cadastro público estiver habilitado. A senha deve ter pelo menos 12 caracteres e no máximo 72 bytes UTF-8. Use `POST /api/v1/auth/login` para obter `access_token`. Use o botão Authorize se disponível ou informe o cabeçalho `Authorization: Bearer <access_token>` na ferramenta HTTP. Trate tokens como segredos.

Chame `GET /api/v1/microsoft/connect` autenticado. Abra o `authorization_url` retornado no navegador e conclua o consentimento. Confira `GET /api/v1/microsoft/status`. O callback precisa estar acessível em localhost.

Chame `POST /api/v1/runs` autenticado com um cabeçalho `Idempotency-Key` único de 8 a 128 caracteres e corpo `{"notify_email": true}`. Use `GET /api/v1/runs/{id}` para acompanhar e `GET /api/v1/runs/{id}/items` para consultar imóveis. Ao concluir, os links privados dos arquivos aparecem na resposta. O envio aceito pelo Graph pode cair no spam.

## 8. Adicionar o painel opcional

Com API e worker ativos, abra outro PowerShell na pasta do frontend.

```powershell
Set-Location C:\projetos\simetrio-front-teste
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
notepad .env.local
npm ci
npm run dev -- --host localhost
```

No editor, configure `VITE_API_BASE_URL=http://localhost:8000`. Abra `http://localhost:5173`, entre ou cadastre-se, conecte Microsoft e atualize o status da conexão. A origem deve constar em `API_CORS_ORIGINS` no backend. Reinicie os processos após alterar o `.env`.

## 9. Agendamento opcional

Para coleta automática de segunda a sexta às 09h45 de São Paulo, configure `SCHEDULED_OWNER_EMAIL` com o e-mail de um usuário ativo que conectou Microsoft. Como alternativa local, crie `scheduled_owner.local.json` na raiz com `{"email":"seu-email"}`. Mantenha API, worker, banco e Redis ativos. Inicie o Beat em outro terminal, usando o mesmo iniciador para apontar o banco à porta correta.

```powershell
.\.venv\Scripts\python.exe scripts\run_api_local.py beat
```

O agendamento compartilha a pasta e envia notificações aos usuários ativos. Confirme os destinatários antes de habilitá-lo.

## 10. Resolver problemas e parar

- **API não pronta** — confira `docker compose --env-file .env -f compose.mysql-local.yml ps`, as portas e a migração. Use `run_api_local.py` para API e worker.
- **Login falha** — confira banco, Redis e senha. Se o token expirou, faça login novamente.
- **Microsoft redirect_uri inválido** — compare o URI Web no Entra com o valor do backend. Confira se o segredo é o valor e se não expirou.
- **Coleta demora** — veja os logs em `logs` e o estado no endpoint da execução. Fontes podem bloquear consultas; respeite bloqueios e limites. Resultados parciais são possíveis.
- **E-mail ausente** — confira spam, a conta conectada e os logs de entrega. Aceitação pelo Graph não confirma chegada à caixa de entrada.
- **Falha de entrega** — para execução parcial ou com falha e Excel local existente, use `POST /api/v1/runs/{id}/retry-delivery`. Pode repetir uploads e envio. Execuções concluídas são recusadas por essa rota.

Pare API, worker, Beat e Vite com Ctrl+C nos respectivos terminais. Para parar os contêineres preservando volumes, execute no backend.

```powershell
docker compose --env-file .env -f compose.mysql-local.yml stop
```

Faça backup do banco, do diretório `output` e dos segredos em armazenamento seguro. Evite `down -v`, que remove volumes. Para transferir a instalação, copie dados e segredos por canal seguro e preserve `TOKEN_ENCRYPTION_KEY` se restaurar conexões existentes.

## 11. Roteiro para uma IA que auxilia a instalação

1. Identifique o sistema operacional, o caminho do backend e o modo escolhido. Use os caminhos reais do usuário nos comandos. Para outro sistema operacional, adapte os comandos de shell e confirme a disponibilidade do Docker.
2. Confira versões e existência de `requirements.lock`, `scripts/preparar.ps1`, `.env.example` e `pipeline.json`. Para o painel, confira também `package.json` e `package-lock.json`.
3. Execute o preparo do backend. Crie `.env` a partir do exemplo somente se não existir. Oriente o usuário a preencher segredos diretamente no arquivo local. Nunca imprima valores de `.env`, tokens ou senhas.
4. Para coletor direto, siga o passo 5. Para API, gere os segredos locais, confira a configuração Microsoft e siga os passos 6 e 7. Inicie o painel apenas se escolhido.
5. Confira `/health/ready` e o estado da conexão Microsoft na API. Registre quais etapas passaram e quais dependem de credenciais ou consentimento. Uma coleta real pode consumir créditos e enviar arquivos e e-mails. Execute-a quando o usuário solicitar.
6. Em falhas, consulte a mensagem e os logs locais sem expor dados sensíveis. Preserve volumes e resultados existentes. Informe o comando que falhou e a próxima ação necessária.
