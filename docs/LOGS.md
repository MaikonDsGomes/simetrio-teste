# Logs operacionais

API, worker, agendador e pipeline gravam JSONL em `logs/AAAA-MM-DD/`. O dia segue `LOG_TIMEZONE=America/Sao_Paulo`. Arquivos são separados por origem, PID e identificador de inicialização: `api-<PID>-<id>.jsonl`, `worker-...`, `scheduler-...` e `pipeline-...`. Isso evita concorrência de processos no mesmo arquivo. O `run_id` identifica a execução dentro de cada linha.

Cada registro possui timestamp com fuso, nível, evento, origem, action, outcome, error_code, user_id, request_id, run_id e metadata permitidos. Duração é registrada nas chamadas HTTP e no pipeline. Status HTTP fica em `metadata.http_status`. Rotas são templates, como `/api/v1/runs/{run_id}`, sem query string. `X-Request-ID` é devolvido pela API e gerado no servidor.

## Identificar o usuário

Após validar JWT e usuário ativo no banco, a API associa o `user_id` à requisição. Login/cadastro/refresh com sucesso também registram o ID. Um ID desconhecido não é atribuído ao usuário em tentativas de login negadas. Consulte `users.id` com acesso administrativo ao banco para identificar o cadastro; os arquivos não registram e-mail.

Executar um pipeline manual propaga `request_id`, `user_id` e `run_id` ao worker e ao subprocesso. A rotina agendada usa o ID do responsável e `trigger=scheduled`. O CLI independente gera um run_id e tem user_id nulo porque não houve autenticação. Os IDs de usuário/requisição/execução registrados são UUIDs válidos. O contexto é limpo entre requisições/tarefas.

Exemplo de investigação por ID (não precisa imprimir documentos nem tokens):

```powershell
rg 'UUID-DA-EXECUCAO' logs --glob '*.jsonl*'
```

Não há endpoint para baixar logs; a pasta não é publicada pela API.

## Segurança e dados registrados

Somente campos explícitos são aceitos pelo logger. Senha, hashes de senha, cabeçalhos, cookies, JWT, refresh token, cache OAuth, códigos/state Microsoft, URL privada/upload, strings de banco, e-mail, IP, CNJ, partes, documentos, prompts e respostas da IA não são serializados nos logs. Valores conhecidos de segredos no ambiente também são descartados dos metadados aceitos. Metadados textuais são limitados em tamanho e formato para impedir injeção de linhas e URLs.

Falhas de login e destinatários podem ser correlacionados pelo HMAC `target_hash`. O segredo próprio `LOG_PSEUDONYM_KEY` permanece no `.env`; sem chave válida o hash é omitido. Não é hash simples de e-mail, e não é identidade confirmada em login negado.

Mensagens livres e tracebacks de logging de bibliotecas/frameworks são reduzidos ao evento `library.message`, preservando nível e contexto. Eventos específicos da aplicação registram o código controlado/tipo da falha. Isso intencionalmente remove o texto livre de diagnóstico que poderia conter segredos.

Os arquivos de evidências, manifestos, Excel e PDFs na pasta `output/` são artefatos distintos e podem conter dados processuais. A sanitização de `logs/` não altera esses entregáveis. O console do CLI preserva suas mensagens existentes; o worker descarta stdout/stderr do subprocesso e mantém eventos estruturados próprios.

## Configuração e retenção

```dotenv
LOG_DIR=logs
LOG_LEVEL=INFO
LOG_TIMEZONE=America/Sao_Paulo
LOG_MAX_FILE_MB=20
LOG_RETENTION_DAYS=30
LOG_PSEUDONYM_KEY=
```

`scripts/gerar_segredos_api.py` preenche uma chave HMAC vazia, sem imprimir seu valor. No Windows, prepare a pasta com a mesma conta que executará API/worker:

```powershell
powershell -File scripts/preparar_logs.ps1
```

O script concede acesso ao usuário atual, SYSTEM e administradores, retirando permissões herdadas da pasta. Se o serviço usar outra conta, configure a ACL para ela antes de iniciar. Para um `LOG_DIR` personalizado, passe `-LogDir` relativo à raiz; o script limita a operação a uma subpasta do projeto. Em Linux, arquivos são criados com modo 600 e diretórios 700, respeitando o usuário do serviço.

Rotação cria segmentos de até aproximadamente `LOG_MAX_FILE_MB`, sem sobrescrever segmentos anteriores. Não há limite total independente da retenção; monitore espaço conforme volume. Na primeira gravação de cada dia, cada processo remove arquivos JSONL mais antigos que o prazo. Sem processos/logs ativos, a limpeza aguarda a próxima gravação. Nenhuma pasta de data é removida recursivamente e outros arquivos são preservados. `logs/` está no `.gitignore`.

Falhas de gravação geram apenas `logging.write_failed` no stderr, sem caminhos nem exceção bruta, e não interrompem a operação. Isso significa que o histórico pode ficar incompleto durante indisponibilidade do disco; o banco continua com a auditoria/histórico já existentes.

## Validação

Testes locais cobrem sanitização com credenciais fictícias, exceção contendo URL de banco, HMAC, correlação de identidade/rota da API, mudança de dia, rotação, retenção, falha de escrita e dois processos gravando arquivos distintos. Nenhum envio Microsoft ou consumo de API externa é necessário para esses testes.
