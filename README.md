# Coletor de leilões judiciais em SP

## Instalação em outro computador

Baixe o backend com `git clone https://github.com/MaikonDsGomes/simetrio-teste.git simetrio-teste-tecnico`.
Consulte o [manual em Markdown](docs/INSTALACAO_LOCAL.md) ou o [PDF](docs/INSTALACAO_LOCAL.pdf) para instalar com ou sem o [painel](https://github.com/MaikonDsGomes/simetrio-front-teste).

Logs estruturados por dia, com proteção de dados sensíveis e correlação por usuário/execução: [guia de logs](docs/LOGS.md).

Para executar a nova API REST com login JWT, banco MySQL, worker e entrega ao OneDrive, consulte o [guia da API](docs/API_REST.md). A execução exige configurar os novos valores no `.env`, iniciar MySQL/Redis e registrar o aplicativo Microsoft Entra.

Originação de imóveis judiciais no Estado de São Paulo com mínimo da última praça >= R$ 2 milhões. Execuções fiscais, Fazenda Pública no polo ativo, regimes fora do escopo e leilões sem vigência são excluídos. A qualificação por CNJ registra o que foi identificado em fontes públicas e as lacunas para conferência.

## Chaves no `.env`

As credenciais ficam em `.env`, na raiz do projeto. O arquivo local já foi criado com as chaves fornecidas de GeckoAPI, Apify e DataJud; Gemini aguarda preenchimento. `.env.example` contém somente os nomes e orientações, sem segredos.

```dotenv
GEMINI_API_KEY=
GEMINI_MODEL=
GECKO_API_KEY=
APIFY_API_TOKEN=
DATAJUD_API_KEY=
```

Edite o `.env` e execute normalmente: os comandos Python e os scripts PowerShell carregam esse arquivo automaticamente. O caminho é relativo à pasta do projeto, independentemente da pasta atual do terminal. Variáveis já definidas no processo têm precedência; se quiser usar o valor do arquivo, remova a definição antiga do terminal ou abra outro terminal. Reinicie uma execução já aberta depois de editar o arquivo. `.env` e suas variantes locais estão no `.gitignore`; apenas `.env.example` pode ser versionado. Não compartilhe o arquivo preenchido.

Em uma instalação nova, copie `.env.example` para `.env` e preencha apenas as fontes que utilizará. O token Apify é compartilhado pelos Actors Mega, Superbid e Sodré Santoro. DJEN, consultas públicas TJSP e coleta direta nos sites não exigem uma API key própria. A presença de uma chave não ativa uma fonte opcional nem aumenta seus limites de consumo. DataJud continua opcional, fora do pipeline padrão.

Para conferir somente presença das credenciais e dependências, sem revelar valores ou consumir APIs:

```powershell
powershell -File scripts/executar_pipeline.ps1 -Diagnostico
```

## Fluxo integrado: coleta, Excel e análise preliminar

Prepare o ambiente com `powershell -File scripts/preparar.ps1`. Para executar o fluxo completo:

```powershell
powershell -File scripts/executar_pipeline.ps1
```

O comando lê `pipeline.json`, coleta as fontes configuradas, cruza anúncios/editais/publicações/consultas públicas por CNJ, seleciona os imóveis e gera `output/pipeline/<execução>/` com:

- `mapeamento.xlsx`: abas existentes preservadas, status da IA e links para os relatórios.
- `analise_preliminar_mapeados.pdf`: checklist dos nove blocos, apenas imóveis mapeados.
- `triagem_preliminar_revisao.pdf`: triagem dos imóveis em Revisar com mínimo da última etapa **igual ou superior** a R$ 2 milhões, impedimentos e diligências.
- `dossies/`, `analises_ia/`, `evidencias/`, manifestos e `relatorio_execucao.md`: fontes, datas, trechos, estados e consumo.

Um CNJ compartilhado é analisado uma vez; os bens e seus preços/fontes permanecem separados. A IA não promove imóveis nem altera os critérios de seleção. Dado indisponível fica explicitamente não identificado; N/A exige justificativa e fonte. Dossiês sem CNJ podem receber triagem documental, sem presumir um processo.

A coleta padrão combina Grupo Lance, Mega direta e via Apify, Zuk via GeckoAPI, site e Apify, PublicJud, DJEN, LEJE e D1 Lance. Os limites e tetos de custo das consultas Apify, chamadas Gecko, documentos e consultas TJSP ficam em `pipeline.json`. Não há garantia de 25 imóveis elegíveis: o total depende das ofertas e das evidências públicas disponíveis. Fontes bloqueadas não interrompem as outras; consulte as abas de execução e os manifestos. O coletor registra 403 e respeita os bloqueios dos portais.

### Configurar a IA depois

A execução funciona sem chave e gera os PDFs com indicação **ANÁLISE IA PENDENTE**, contendo apenas informações documentais. Esses arquivos ainda não constituem análise por LLM. Para ativá-la, preencha `GEMINI_API_KEY` e `GEMINI_MODEL` no `.env` local. Não é necessário exportar as chaves no terminal.

Em `pipeline.json`, preencha `ia.precos_usd_milhao.entrada` e `.saida` com os preços atuais do modelo escolhido. Consulte os [preços oficiais do Gemini](https://ai.google.dev/gemini-api/docs/pricing) antes de preencher. Em uma modalidade gratuita aplicável ao modelo escolhido, informe entrada e saída como 0; os limites de requisições e as cotas do Google continuam valendo. A aplicação exige ambos para controlar `ia.limite_usd` (padrão US$ 2), além dos limites de casos, requisições, contexto e saída. Reserva o custo conservador antes de cada tentativa, inclusive falhas de resultado incerto; por isso a reserva pode ser superior ao custo observado. Os preços configurados precisam estar corretos para esse controle. Não grave chaves no arquivo.

Para retomar sem coletar ou cobrar novamente análises válidas idênticas:

```powershell
powershell -File scripts/executar_pipeline.ps1 -Retomar "output/pipeline/PASTA_DA_EXECUCAO"
```

Para analisar uma planilha anterior, preservando sua data de coleta e suas evidências:

```powershell
powershell -File scripts/executar_pipeline.ps1 -SomenteAnalise "output/coleta_sites_diretos_final_20261214.xlsx"
```

Outras opções: `-SomenteColeta`, `-Diagnostico`, `-Saida PASTA` e `-Config ARQUIVO`. O retorno 2 indica execução parcial com IA pendente; Excel e PDFs ficam disponíveis. Retomadas usam a mesma pasta e o orçamento acumulado. Mudança de modelo, dossiê, prompt ou schema exige nova análise. Não execute duas análises simultâneas na mesma pasta; em interrupção abrupta, confirme que nenhum processo está ativo antes de remover `.analise.lock`. A IA usa o SDK oficial `google-genai` e `generate_content`, com saída JSON estruturada e sem ferramentas externas; URLs, documentos e atos públicos são tratados como dados, e referências, trechos e valores são validados antes de publicar a resposta. Revisão humana continua necessária.

### Leilão Imóvel — fonte opcional em piloto

O adaptador `leilaoimovel` descobre anúncios judiciais em SP com filtro de R$ 2 milhões e preserva praças, documentos, descrição e processos citados. Os critérios atuais continuam aplicados ao mínimo da **última praça**, à classe e ao processo principal. CNJ citado em ônus da matrícula não é promovido automaticamente a processo da alienação; referências ambíguas seguem em revisão. A deduplicação usa as mesmas chaves de identidade do restante da coleta.

Piloto isolado, até 20 anúncios, sem IA, APIs pagas ou consultas judiciais novas:

```powershell
.\.venv\Scripts\python.exe -m scripts.piloto_leilaoimovel --base output/coleta_sites_diretos_final_20261214/evidencias.json
```

O piloto gera uma pasta nova com Excel, evidências, manifesto e `piloto.json`, incluindo a comparação de identidade com a base informada. Retorno 2 indica falha ou coleta parcial; nenhuma correspondência encontrada não comprova imóvel novo. `--http` seleciona HTTP explicitamente; `--offline` reprocessa somente cache disponível. Não há troca automática de canal após bloqueio.

**Validação em 15/12/2026:** HTTP e navegador local receberam bloqueio no `robots.txt` (navegador: HTTP 403). O piloto foi encerrado com zero anúncios lidos. O parser foi validado com recorte dos blocos públicos inspecionados no navegador. A fonte permanece fora de `pipeline.json` até validação operacional bem-sucedida. Para selecioná-la explicitamente: `python -m coletor.main --fonte leilaoimovel --leilaoimovel-navegador --paginas 2 --limite 20 --saida output/leilaoimovel.xlsx`. Para coleta junto às demais, use `--leilaoimovel --leilaoimovel-navegador`; no pipeline, adicione `leilaoimovel` à lista `fontes` e configure `coleta.leilaoimovel_navegador`. Detalhes em [LEILAOIMOVEL_PILOTO.md](docs/LEILAOIMOVEL_PILOTO.md).

### Zuk direta e consultas judiciais

O adaptador `zuk_site` normaliza `precoInicio=2000000`, remove `precoFim`, segue a paginação publicada e extrai CNJ, partes anunciadas, vara, descrição, praças e documentos reconhecidos. O filtro de busca apenas descobre candidatos: a seleção confirma o mínimo da última etapa; etapa posterior incompleta permanece em revisão. Para executar isoladamente: `python -m coletor.main --fonte zuk_site --paginas 25 --triangular --saida output/zuk.xlsx`.

**Validação de 15/12/2026:** o acesso direto à Zuk retornou HTTP 403 em robots.txt. O conector registra a falha e não contorna o bloqueio. Os parsers foram testados com HTML de referência; a cobertura do HTML atual ainda depende de acesso público permitido. Gecko é uma alternativa distinta, ativada explicitamente com chave e limite de chamadas. Não há promessa de acesso integral a autos, documentos restritos ou eproc. A consulta TJSP preserva as limitações encontradas e pode seguir processos relacionados explicitamente vinculados, respeitando `tjsp_max_relacionados` e o limite total.

A validação com a coleta de 14/12 preservou 15 mapeados e selecionou 13 imóveis em revisão para triagem; foram produzidos os dois PDFs pendentes de IA, com zero chamadas Gemini. Detalhes em [IMPLEMENTACAO_ZUK_IA.md](docs/IMPLEMENTACAO_ZUK_IA.md).

## Instalação reproduzível

Python 3.11 ou superior. No PowerShell, na pasta do projeto:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe scripts/instalar_ocr.py
.\.venv\Scripts\python.exe -m coletor.diagnostico
```

Alternativa: `scripts/preparar.ps1` cria o ambiente e instala o lock. `requirements.txt` descreve as faixas para futuras atualizações; `requirements.lock` registra as versões verificadas. OCR usa os dados por/eng do repositório oficial Tesseract e roda localmente via PyMuPDF. O instalador registra origem e SHA-256 em `.tools/tessdata/manifesto.json`. Sem idioma disponível, o campo permanece pendente e o erro é documentado; `--sem-ocr` desativa OCR.

## Execução completa com fontes públicas e cache Gecko

```powershell
.\.venv\Scripts\python.exe -u -m coletor.main --entrada dados/amostra_validada.csv --descobrir-djen --djen --tjsp --segundo-grau --tjsp-max-processos 15 --pdf-max 25 --paginas 6 --djen-paginas 8 --limite 200 --zuk-api --zuk-pdp --gecko-max-chamadas 0 --saida output/nova_entrega.xlsx
```

O orçamento Gecko padrão é ZERO chamadas novas. As respostas do cache do dia podem ser usadas sem chave. O processo continua por outros canais se o cache/chave estiver ausente ou o teto for atingido. `--gecko-max-chamadas N` autoriza no máximo N tentativas novas, incluindo retentativas PLP/PDP, para aquela execução. `--gecko-sem-cache` ignora somente o cache Gecko; `--sem-cache` refaz também as consultas HTTP públicas sem reutilizar as respostas armazenadas. Configure `GECKO_API_KEY` no ambiente local; não grave a chave no projeto. A documentação da Gecko informa 1 crédito por requisição PLP/PDP: [PLP](https://geckoapi.com.br/docs/portalzuk-com-br-plp/) e [PDP](https://geckoapi.com.br/docs/portalzuk-com-br-pdp/). A métrica de tentativas não confirma a cobrança efetiva da conta.

Para reprocessar sem rede, acrescente `--offline` e escolha outra saída. O cache é diário, referenciado no horário de São Paulo. Data/horário das capturas são preservados: o reprocessamento não torna uma evidência antiga atual. Não há acesso offline a um documento/consulta ausente no cache.

## Fontes, controles e limites

- Grupo Lance: catálogo paginado e detalhes públicos, links de edital e processo. Os cards de imóveis relacionados não alimentam o preço do lote corrente.
- Zuk: GeckoAPI PLP/PDP opcional e adaptador direto. PDP é priorizado quando o último estágio é incompleto ou pode alcançar o corte. Campo ausente não é inferido da primeira praça ou da avaliação.
- Mega: adaptador direto; acesso atual pode ser bloqueado pela origem.
- Mega via Apify: opt-in com `--mega-apify`; usa o Actor `joaosanti86/mega-leiloes-brasil-monitor`, limitado a imóveis judiciais em SP, corte de preço atual padrão de R$ 2 milhões, até 200 resultados e teto padrão de US$ 1 por execução. Ajuste o corte com `--mega-apify-preco-minimo` e o máximo com `--mega-apify-max-resultados` (até 3.000 no Actor). Configure `APIFY_API_TOKEN` no processo local. A chave é o token Apify; não existe uma chave separada emitida pela Mega para esse Actor. O preço atual filtra candidatos; a elegibilidade continua baseada no campo explícito do mínimo da última praça (`valorSegundaPraca` etc.), nunca inferido do lance atual.
- DJEN: descoberta por texto e publicações por CNJ, sem chave. Atos são armazenados por data e tipo. Referência ao CNJ isoladamente não altera a situação de um imóvel.

### Mega diretamente pelo site

`python -m coletor.main --fonte mega --mega-navegador --triangular --paginas 100 --pdf-max 200 --tjsp-max-processos 100 --saida output/mega_direto.xlsx`

O coletor usa a busca pública `/sp`, fixa `valor_min=2000000`, retira o teto `valor_max` e preserva os demais filtros na paginação publicada pelo portal. Para usar outra busca Mega, informe `--mega-url "https://www.megaleiloes.com.br/sp?..."`. O mínimo continua normalizado para R$ 2 milhões, e o preço do filtro é apenas descoberta. A seleção considera o mínimo da última etapa do anúncio, edital e evidências.

O modo navegador exige `pip install -r requirements-navegador.txt`. Em Windows com Edge instalado, utiliza esse navegador em contexto isolado, sem perfil pessoal ou login. Outro canal pode ser definido por `MEGA_BROWSER_CHANNEL`. Alternativamente, instale o Chromium com `PLAYWRIGHT_BROWSERS_PATH` apontando para `.tools/ms-playwright` e execute `python -m playwright install chromium`. São respeitados robots.txt, respostas de bloqueio e verificações humanas; não há mudança de identidade, solução de captcha ou proxy.

Os anúncios fornecem CNJ, autor/réu anunciados, vara, localização, título/objeto, status, praças e documentos. Outros rótulos como fórum, controle, leiloeiro, avaliação anunciada, incremento e lances ficam em `qualificacao.anuncio_padronizado` e como evidências `anuncio:<campo>`. Não são confundidos com dívida ou avaliação homologada judicialmente. O painel `.summary-info` isola as praças do lote dos cards de imóveis relacionados. A etapa única `Data/mínimo` também é preservada como primeira e última quando não há outra praça anunciada.

As capturas renderizadas são arquivadas em `cache/<data>/browser-<hash>.html` e reaproveitadas no mesmo dia. O modo HTTP comum permanece disponível sem `--mega-navegador`. `--mega-apify` é uma alternativa distinta e não pode ser combinado com o modo navegador. Nenhuma API key Mega é exigida para a coleta direta.

Para executar as fontes integradas com Mega direta e sem cobrança nova de APIs, use `powershell -File scripts/coletar_sites.ps1 -Saida output/coleta_sites.xlsx`. Nesse script, Zuk/Gecko usa apenas o cache existente; o restante segue os conectores públicos e seus limites de acesso.

### Cruzamento antes de gerar a planilha

O catálogo padrão inclui `publicjud`, que consulta formulários públicos e extrai o conteúdo dos editais e seus anexos, sem chave de API. Para executar somente essa fonte: `python -m coletor.main --fonte publicjud --triangular --paginas 30 --saida output/publicjud.xlsx`. O filtro final continua exigindo comprovação dos critérios. Editais com vários imóveis permanecem em revisão até que cada objeto seja individualizado.

A descoberta DJEN aceita editais imobiliários com data futura mesmo quando o texto não contém preço literal, permitindo analisar regras de percentual e documentos anexos. Em `--triangular`, o coletor também segue URLs específicas de lotes Mega/Zuk/Grupo Lance encontradas no conteúdo dos editais, até `--anuncios-via-editais-max` (100 por padrão). Links genéricos de homepage não identificam um lote e não são usados para transferir dados.

O enriquecimento prioriza preço acima do corte, menos lacunas e presença de documentos. A fila operacional indica o edital como próxima consulta para preço, objeto e identidade. Downloads e extrações de um mesmo PDF são compartilhados dentro da execução; a interpretação por imóvel e as evidências continuam individuais.

Para avaliar outro Actor Mega, use `--mega-apify-actor autor/nome --mega-apify-input input.json`. O token continua sendo `APIFY_API_TOKEN`, sem uma segunda chave Mega. O input precisa corresponder ao schema do fornecedor e o retorno precisa conter URLs de lotes e campos reconhecidos pelo adaptador (`codigoLote`, `numeroProcesso`, `valorSegundaPraca`, `dataSegundaPraca`, `urlEdital` etc.). O limite de cobrança Apify continua aplicado na chamada; campos incompatíveis ficam ausentes e seguem para revisão. A troca do Actor exige validar sua cobertura e seu contrato de dados antes de uso em produção.

Para uma coleta ampliada, configure `GECKO_API_KEY` e `APIFY_API_TOKEN` no terminal e execute `powershell -File scripts/coletar_ampliado.ps1 -Saida output/nova_coleta.xlsx`. O script solicita até 3.000 resultados Mega, limita a execução Apify a US$ 2, permite até 97 chamadas Gecko novas e executa extração de editais, DJEN, TJSP, classificação, Excel e checklist PDF. Esses valores são tetos, não garantia de quantidade. Para reutilizar uma coleta Mega sem cobrar outro Actor, use `-DatasetMega caminho/do/dataset.json`. Um dataset bruto de cada nova execução Mega passa a ser arquivado em `cache/apify/<run_id>.json`.

Dados ausentes em outra fonte complementam o registro e não criam divergência numérica. Uma publicação oficial datada de execução ou cumprimento pode identificar a fase executiva de um processo cuja capa ainda informa classe genérica. A classe original e as evidências são preservadas. Execução fiscal, conflitos materiais e ausência de prova dos critérios de seleção permanecem sujeitos aos filtros. `--sdd` é mantido por compatibilidade e usa a mesma classificação padrão, sem promoção automática de registros com critérios pendentes.

Use `--triangular` para ativar a descoberta de editais no DJEN, a consulta de publicações por processo e a consulta pública ao TJSP. Os comandos existentes com `--descobrir-djen --djen --tjsp` já ativam essas etapas. A planilha é gerada depois do cruzamento.

```powershell
.\.venv\Scripts\python.exe -m coletor.main --triangular --djen-paginas 30 --pdf-max 100 --tjsp-max-processos 100 --sem-checklist-pdf --saida output/coleta_triangulada.xlsx
```

O coletor lê os editais PDF associados ao lote e também o texto publicado no DJEN. Para usar dados de uma publicação em um anúncio, procura o link do lote, a matrícula com cartório ou o código da Mega junto ao nome do leiloeiro. O CNJ permite consultar classe, partes e movimentos públicos sem vincular automaticamente os imóveis do mesmo processo. Para lotes da Mega sem CNJ, o coletor pode consultar o DJEN pelo código do lote. `--djen-max-buscas-lote 25` controla esse teto e `0` desativa a busca por código.

O Excel preserva o link, o trecho e a data da publicação quando disponíveis. Múltiplos lotes no mesmo edital, divergências de praça e suspensões ou retificações vinculadas ao imóvel podem exigir revisão. O resultado depende dos documentos e processos disponíveis nas fontes públicas.
- TJSP: capa pública e movimentos do e-SAJ; consulta unificada observada no formulário público quando necessária. Captcha, autos restritos, migração e layouts não reconhecidos são registrados com o próximo link de consulta. `--segundo-grau` segue até 3 links de recursos identificados publicamente por CNJ; não pesquisa indiscriminadamente nem entra em autos autenticados.
- Sodré Santoro retornou 403 na sondagem anterior. Biasi foi sondada, mas não possui adaptador nesta versão.
- DataJud permanece desativado no fluxo de originação. `--datajud` retorna mensagem explícita; a chave não é usada.

`--sem-fonte NOME` desativa canais individualmente. `--paginas` limita páginas dos catálogos, `--djen-paginas`/`--djen-dias` limitam descoberta oficial e `--limite` limita URLs por fonte. `--pdf-max` e `--tjsp-max-processos` limitam enriquecimentos por execução. Pendências de teto não apagam candidatos. `--sem-pdf` mantém apenas os links de documentos.

Para executar somente o Actor da Mega, configure `APIFY_API_TOKEN` na sessão PowerShell e rode `python -m coletor.main --fonte mega --mega-apify --mega-apify-preco-minimo 2000000 --mega-apify-max-resultados 3000 --mega-apify-teto-usd 1 --saida output/mega_apify.xlsx`. O teto monetário e o número máximo de resultados podem ser ajustados com `--mega-apify-teto-usd` e `--mega-apify-max-resultados`. O padrão limita a cobrança do Actor a US$ 1 por execução; a disponibilidade de orçamento/tarifas da plataforma Apify também depende da conta. A autenticação é enviada no cabeçalho HTTP, nunca como parâmetro de URL.

Veja [configuração detalhada do Actor Mega via Apify](docs/APIFY_MEGA.md).

O cliente respeita pausa mínima por domínio, bloqueios 401/403/429 e robots.txt. Respostas 404/410 do arquivo robots indicam ausência da política, conforme [RFC 9309](https://www.rfc-editor.org/rfc/rfc9309.html#section-2.3.1.3); timeout/5xx não liberam acesso. Nenhum captcha, login ou bloqueio é contornado. Para investigar o ambiente sem consumir créditos: `python -m coletor.diagnostico --rede`.

## Evidências, PDF e critérios de seleção

Cada evidência guarda campo, valor, fonte, URL, documento/página, trecho, consulta, data/tipo do ato e método. PDFs são arquivados com SHA-256, texto por página e OCR quando necessário. OCR e extrações inconclusivas exigem revisão. Os formatos suportados incluem editais numerados de duas praças e alienação judicial em etapa única; outros formatos continuam na fila.

O mínimo percentual só é calculado quando existe base inequívoca, com regra, expressão e trecho registrados. Atualização expressa da avaliação é diferenciada do valor original. Mais de um bem/valor não associado impede a aplicação automática. Valor da causa, débito homologado, avaliação e mínimo anunciado permanecem separados.

Para contar um imóvel, a classificação e a revalidação exigem evidências dos critérios de seleção: localização em SP, vínculo a processo TJSP, execução ou cumprimento de sentença judicial, objeto ofertado, mínimo da última etapa igual ou superior a R$ 2 milhões, data futura e status válido, além da ausência de execução fiscal ou Fazenda Pública no polo ativo. Autor, matrícula, consulta integral dos autos e êxito no e-SAJ não são requisitos de contagem. A matrícula e outros identificadores ajudam a deduplicar e conciliar fontes; conflito em critério de seleção mantém o lote em revisão. Processo restrito, CAPTCHA ou migração para eproc não impede a contagem quando o anúncio e as evidências públicas comprovam os critérios.

A base `dados/amostra_validada.csv` é uma captura histórica, não uma garantia de vigência. Seus campos entram como pendentes de revalidação. O campo `identidade` permite confirmar uma identificação alternativa suficiente quando não há matrícula/CRI publicamente disponíveis; a justificativa deve descrever o bem sem ambiguidade.

## Revisão e qualificação

`revisao_manual.csv` continua compatível como histórico de consulta por CNJ. `revisao_campos.csv` permite confirmar ou resolver cada campo com URL, data, responsável e justificativa. Veja [manual de revisão](docs/REVISAO.md). Para mudar o caminho: `--revisao-manual` e `--revisao-campos`.

### Regra da última praça e revisão de exclusões

O corte é aplicado à etapa anunciada de maior número. Se há uma única etapa numerada como 1, ela é também a última praça. Uma etapa posterior sem mínimo ou data continua sendo a última e leva o lote para revisão. O parser aceita um edital que só anuncia a 1ª praça como uma única etapa anunciada, sem exigir o rótulo literal “praça única”.

Ao reprocessar uma planilha com `Descartados`, o coletor verifica exclusões cujo único motivo registrado exigia a segunda praça ou considerava insuficiente a primeira. Só registra a revogação quando a nova captura confirma a praça única, mínimo, data futura, imóvel em SP, natureza judicial, objeto e status válido. O evento conserva decisão anterior, decisão atual e URL da evidência no sidecar `<nome-da-saída>.historico_decisoes.json`, além de aparecer nas observações do imóvel. Para manter a planilha antiga intacta e gerar outra, informe `--historico planilha-anterior.xlsx` junto com um novo `--saida`.

O checklist segue os campos do material fornecido e é compartilhado pelos imóveis do mesmo CNJ. Trechos sobre penhora, avaliação, crédito ou suspensão são apresentados como candidatos à conferência; a ausência de trecho não prova inexistência. As fichas relacionam os bens e preservam suas particularidades.

## Artefatos e validação

A saída XLSX contém Resumo, Mapeamento, Revisar, Descartados, Execução, Evidências, Qualificação, Fila operacional e Conferência. A pasta de mesmo nome guarda JSON auditável, CSVs por CNJ, fila de revisão, manifesto e relatório por canal. Uma nova execução deve usar caminho novo para preservar a comparação.

Cada execução também gera `checklists_preliminares.pdf` nessa pasta, com as fichas de todos os processos associados a imóveis elegíveis ou em revisão que tenham CNJ identificado. Os checklists incluem os campos do modelo, fontes e links quando localizados; campos sem dado público ficam marcados como não identificados. Para uma rodada somente com planilha, use `--sem-checklist-pdf`. Para gerar o PDF de uma planilha existente: `python scripts/gerar_checklists_pdf.py --workbook output/nova_entrega.xlsx --evidence-dir output/nova_entrega --output output/nova_entrega/checklists_preliminares.pdf`.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m coletor.validar_saida output/nova_entrega.xlsx
```

O validador reabre a planilha e confere contagens, abas, links e expressões. O recálculo das fórmulas depende de Excel/LibreOffice; o XLSX solicita recálculo ao abrir. Valores em cache das fórmulas não são certificados.

Veja [matriz de requisitos](docs/MATRIZ_REQUISITOS.md), [execuções observadas](TESTES.md) e [relatório da implementação](docs/IMPLEMENTACAO.md). A meta de dados permanece 25 imóveis únicos revalidados; uma execução abaixo da meta é identificada como parcial.
