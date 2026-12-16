# API REST: autenticação, execução e entrega Microsoft

Logs por dia, identificação do usuário e investigação por execução: [LOGS.md](LOGS.md).

## O que foi implementado

- FastAPI com autenticação por access JWT curto e refresh token rotativo. Refresh tokens são armazenados como SHA-256; senhas usam bcrypt e limite explícito de 72 bytes UTF-8.
- MySQL via SQLAlchemy e migração Alembic para usuários, conexões Microsoft cifradas, execuções, artefatos, linhas do Excel e auditoria.
- Redis/Celery para execução assíncrona do pipeline já existente. A API retorna `202`; cliente consulta status, resultado e itens sem manter a chamada HTTP aberta.
- Chave `Idempotency-Key` impede que repetição de uma chamada POST gere nova coleta. Execução completa usa o `pipeline.json` aprovado; não recebe URLs, flags ou tetos arbitrários do cliente.
- OAuth Authorization Code para conectar o OneDrive do próprio usuário. O callback é uma exceção ao JWT porque é redirecionamento do Microsoft; é protegido por estado aleatório, single-use e validade de 10 minutos.
- Excel e os dois PDFs são enviados para `OneDrive/Simetrio/leiloes/AAAA-MM-DD-HH-MM-SS-<id>/`. O horário é o de São Paulo, a identificação torna cada execução única e a repetição da entrega reutiliza essa pasta.
- A execução manual envia para o e-mail de cadastro do solicitante. A rotina diária executa uma única coleta de segunda a sexta às 09h45, compartilhando o resultado e enviando e-mail individual para cada usuário ativo cadastrado no banco. Usuários inativos não recebem. A lista de destinatários é fixada quando a execução é criada.
- O e-mail inclui o link da pasta e de cada arquivo. Antes do envio, o serviço concede acesso autenticado de leitura à pasta para aquele destinatário. Restrições do tenant/OneDrive podem impedir compartilhamento externo; a falha é registrada sem impedir o envio aos outros usuários.
- `POST /runs/{id}/retry-delivery` repete importação/upload/e-mail a partir do Excel local sem refazer a coleta.
- Login e cadastro têm rate limit compartilhado via Redis; se Redis estiver indisponível, a autenticação falha fechada.

## Endpoints

Os endpoints de negócio exigem `Authorization: Bearer <access_token>`. Somente cadastro/login/refresh e callback OAuth são públicos por função de protocolo. A documentação interativa fica em `/docs`.

| Método | Caminho | Uso |
|---|---|---|
| POST | `/api/v1/auth/register` | Criar conta (se `API_PUBLIC_REGISTRATION=true`) |
| POST | `/api/v1/auth/login` | Receber access e refresh tokens |
| POST | `/api/v1/auth/refresh` | Rotacionar refresh token |
| POST | `/api/v1/auth/logout` | Revogar refresh token do usuário |
| GET | `/api/v1/microsoft/connect` | Obter URL OAuth para conectar OneDrive |
| GET | `/api/v1/microsoft/callback` | Callback Graph protegido por OAuth state single-use |
| GET / DELETE | `/api/v1/microsoft/status`, `/disconnect` | Ver/remover conexão Microsoft |
| POST | `/api/v1/runs` | Iniciar pipeline; enviar `Idempotency-Key` e retorna 202 |
| GET | `/api/v1/runs` | Histórico do próprio usuário |
| GET | `/api/v1/runs/{id}` | Status, resumo, links dos artefatos e pasta OneDrive |
| GET | `/api/v1/runs/{id}/items` | Linhas mapeadas, em revisão ou descartadas, com paginação |
| POST | `/api/v1/runs/{id}/retry-delivery` | Repetir entrega sem nova coleta quando Excel local existir |
| GET | `/health/live`, `/health/ready` | Saúde da API e dependências |

## Configuração no `.env`

1. Copie os nomes de `.env.example` para o `.env` local. As credenciais não devem entrar no Git.
2. Gere as senhas locais de MySQL, o segredo JWT e a chave Fernet sem imprimir os valores:

   ```powershell
   .\.venv\Scripts\python.exe scripts\gerar_segredos_api.py
   ```

   O script preserva outros valores existentes e só preenche os campos vazios/`CHANGE_ME`.
3. Se ainda não existirem, defina `MYSQL_DATABASE=simetrio`, `MYSQL_USER=simetrio` e `REDIS_URL=redis://127.0.0.1:6379/0`.
4. Para gerar esses segredos manualmente, em PowerShell:

   ```powershell
   .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(48))" # JWT_SECRET_KEY
   .\.venv\Scripts\python.exe -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())" # TOKEN_ENCRYPTION_KEY
   ```

5. Cadastre um aplicativo no Microsoft Entra ID, configure o tipo de conta (pessoal, organizacional ou ambos), URI de redirecionamento `http://localhost:8000/api/v1/microsoft/callback` e preencha `MICROSOFT_CLIENT_ID` e `MICROSOFT_CLIENT_SECRET`. O redirect configurado no `.env` precisa coincidir exatamente.
6. Conceda consentimento para os escopos delegados `openid profile offline_access User.Read Files.ReadWrite Mail.Send`. `Files.ReadWrite` funciona para contas pessoais e de trabalho/escola. A permissão app-folder mais restrita não funciona para o cenário de conta organizacional geral. Em tenant corporativo, um administrador pode precisar aprovar o consentimento.
7. `MICROSOFT_AUTHORITY=common` serve apenas se o registro Entra aceitar os dois tipos de conta. Ajuste para `organizations` ou tenant específico se a política exigir.

O cache OAuth por usuário é cifrado com `TOKEN_ENCRYPTION_KEY` e guardado no MySQL para que a fila consiga renovar tokens. Perder essa chave invalida essas conexões: os usuários precisarão conectar novamente. Segredos globais de serviço ficam exclusivamente no `.env`/secret manager.

## Execução local no Windows

Em um terminal, prepare o ambiente e levante MySQL/Redis:

```powershell
powershell -File scripts/preparar.ps1
docker compose --env-file .env -f compose.api.yml up -d
```

Após configurar `DATABASE_URL` e `JWT_SECRET_KEY`, aplique a migração:

```powershell
.\.venv\Scripts\alembic.exe upgrade head
```

Abra dois terminais na raiz do projeto:

```powershell
powershell -File scripts/iniciar_api.ps1
powershell -File scripts/iniciar_worker.ps1
```

API e documentação: `http://127.0.0.1:8000/docs`. O worker usa `--pool=solo`, adequado para o desenvolvimento local no Windows. Em Linux/produção, use um worker gerenciado, mantenha Redis/MySQL privados e configure `API_CORS_ORIGINS` apenas para o frontend real.

### Ativar o agendamento diário

Cadastre e conecte à Microsoft a conta que será responsável por guardar os relatórios e enviar os e-mails. Defina `SCHEDULED_OWNER_EMAIL` no `.env` com o **e-mail de cadastro local** dessa conta. O OneDrive e a caixa de saída usados serão os da identidade Microsoft conectada a ela.

Além da API, Redis, MySQL e worker, abra um terceiro terminal:

```powershell
powershell -File scripts/iniciar_agendador.ps1
```

O Celery Beat agenda segunda a sexta às **09h45 America/Sao_Paulo**, incluindo feriados que caiam nesses dias. API/worker/agendador e o computador precisam estar ligados. O e-mail sai após o processamento. Execute apenas um Beat. Uma chave por responsável/data evita criar duas execuções da mesma agenda; execução manual usa sua própria chave e continua disponível em `POST /api/v1/runs`.

No iniciador local, `SCHEDULED_OWNER_EMAIL` pode ser definido no ambiente. Quando vazio, o sistema consulta `scheduled_owner.local.json`, arquivo local ignorado pelo Git, com a propriedade `email` do responsável conectado. Inicie o Beat com `python scripts/run_api_local.py beat` usando o ambiente virtual.

Não existe configuração automática de serviço do Windows neste patch. Fechar o terminal do Beat interrompe o agendamento. O estado do Beat fica em `output/scheduler/`; nenhuma chamada externa ou envio real é feito ao apenas iniciar/importar o código.

Cada destinatário tem o status `accepted` (Graph aceitou o envio) ou `failed` em `summary.deliveries` de `GET /api/v1/runs/{id}`. A retomada de entrega tenta novamente apenas e-mails que ainda não foram aceitos e reutiliza a pasta/arquivos existentes. Se houver interrupção entre aceitação pelo Graph e gravação no banco, um envio pode se repetir na retomada; não há garantia de envio exatamente uma vez.

Para aceitar convites sem e-mail de convite separado, o serviço usa Graph `invite` com `roles=[read]`, `requireSignIn=true` e `sendInvitation=false`, seguido de `sendMail`. As permissões delegadas existentes `Files.ReadWrite` e `Mail.Send` são usadas; a política do tenant continua se aplicando. [Referência do Graph](https://learn.microsoft.com/en-us/graph/api/driveitem-invite?view=graph-rest-1.0).

## Limites e segurança operacional

- A API não cria link anônimo de compartilhamento; `webUrl` segue as permissões da conta Microsoft que autorizou. A conta autenticada poderá abrir os arquivos e compartilhar segundo sua política.
- `Mail.Send` delegado envia da identidade Microsoft conectada e requer consentimento. `202 Accepted` do Graph confirma aceitação, não entrega final.
- O limite de upload usa sessão retomável em blocos acima de 4 MiB. Falhas de upload/e-mail deixam a execução parcial e o endpoint de retry reutiliza os arquivos locais.
- A coleta pode durar até `API_MAX_RUN_SECONDS`; o Celery aplica limite equivalente. MySQL e Redis precisam ter persistência/backups adequados ao ambiente.
- O banco retém histórico e linhas do Excel sem política automática de expurgo. Defina retenção/backups antes de uso com dados de produção.
- O JWT de acesso não é revogado imediatamente no logout; expira em 15 minutos por padrão. O refresh token é revogado e rotacionado no uso.
- Para disponibilizar à internet: HTTPS, segredo forte, registro Entra aprovado, e-mail Microsoft consentido, firewall, backups, monitoramento e política de retenção são necessários. Este patch não cria infraestrutura pública nem testa tenant real.

## Referências oficiais

- [Fluxo OAuth authorization code no Microsoft identity platform](https://learn.microsoft.com/en-us/entra/identity-platform/v2-oauth2-auth-code-flow)
- [Permissões do Microsoft Graph para OneDrive](https://learn.microsoft.com/en-us/onedrive/developer/rest-api/concepts/permissions_reference)
- [Upload retomável no OneDrive/SharePoint via Graph](https://learn.microsoft.com/en-us/graph/api/driveitem-createuploadsession?view=graph-rest-1.0)
- [Enviar e-mail com Microsoft Graph](https://learn.microsoft.com/en-us/graph/api/user-sendmail?view=graph-rest-1.0)
