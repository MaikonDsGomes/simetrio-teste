# Leilão Imóvel: integração e piloto em 15/12/2026

## Resultado operacional

O adaptador foi integrado como fonte opcional. O piloto automatizado, limitado a 20 anúncios e duas páginas, não conseguiu consultar o catálogo: o navegador local recebeu **HTTP 403 no robots.txt**. Uma consulta HTTP independente também recebeu a página de verificação do Cloudflare. Não houve contorno, login, proxy, mudança de identidade ou fallback automático.

O navegador de inspeção conseguiu mostrar a busca pública com 244 candidatos e 13 páginas e o detalhe do imóvel 3183427. Isso permitiu identificar o HTML e construir um recorte para regressão, mas não comprova que o canal automatizado do coletor esteja operacional. O recorte de teste é identificado em `tests/fixtures/ORIGEM.md` e não alimenta o piloto real.

Artefatos reais, em `output/piloto_leilaoimovel_20261215/`:

- `piloto.json`: situação, limites, base de comparação e erro de acesso.
- `mapeamento.xlsx`: nenhuma linha nova mapeada; falha registrada na aba Execução.
- `mapeamento/manifesto.json`, `evidencias.json` e relatório: execução auditável.

Anúncios lidos: **0**. Ganho de novos elegíveis: **não aferido**. A comparação estava configurada contra `output/coleta_sites_diretos_final_20261214/evidencias.json`, mas não houve amostra nova para medir sobreposição. A fonte não foi ativada em `pipeline.json` nem no padrão da CLI; o restante da coleta mantém seu comportamento.

## Comportamento implementado

- Busca HTTPS restrita ao catálogo SP, modalidade judicial (`venda=3`, `estado=35`), mínimo de descoberta R$ 2 milhões e remoção do teto de preço.
- Paginação pelos links publicados, preservação dos filtros, parada por limite, repetição ou catálogo vazio. Resultados anteriores são preservados se uma página seguinte falhar.
- Leitura do painel desktop de praças, isolado do painel móvel repetido e de conteúdo externo. Etapa posterior sem preço/data permanece incompleta; avaliação e preço de destaque não preenchem o mínimo da praça.
- Descrição integral e leiloeiro original em `qualificacao`, documentos públicos etiquetados, objeto ofertado separado do histórico posterior de ônus, processo anunciado e referências processuais com trechos.
- CNJ com dígito verificador; múltiplas referências ou referência em histórico de ônus não definem automaticamente processo principal. Classe judicial não é preenchida por menção genérica na descrição. O fluxo existente de edital, DJEN e TJSP continua responsável pelo enriquecimento.
- Matrícula/cartório individualizados somente quando reconhecidos de forma segura. Múltiplas matrículas geram revisão material. Os critérios em `filtros.py`, a revalidação e a deduplicação existente não foram alterados.
- Capturas e evidências mantêm data do arquivo ao reprocessar cache. `--offline` não abre navegador.
- Sem chaves novas ou dependências novas; reutiliza BeautifulSoup, ClienteHTTP e NavegadorPublico.

## Execução e integração

Piloto reproduzível, sem serviços pagos, IA, PDFs ou consultas judiciais novas:

```powershell
.\.venv\Scripts\python.exe -m scripts.piloto_leilaoimovel --base output/coleta_sites_diretos_final_20261214/evidencias.json
```

Cada piloto cria saída própria e retorna 2 em caso de falha/parcialidade. `--saida` exige pasta nova; `--limite` aceita 1 a 20 anúncios e `--paginas`, 1 a 3. Para HTTP, usar `--http`; para replay, `--offline --cache CAMINHO`. Nenhum bloqueio provoca troca de canal.

Coleta integrada explícita, com os limites normais de enriquecimento:

```powershell
.\.venv\Scripts\python.exe -m coletor.main --leilaoimovel --leilaoimovel-navegador --triangular --paginas 25 --saida output/coleta_com_leilaoimovel.xlsx
```

O pipeline aceita `leilaoimovel` em `fontes`, `coleta.leilaoimovel_navegador` (padrão true) e `coleta.leilaoimovel_url`. A inclusão na lista deve ocorrer após coleta operacional validada. A API que já delega ao pipeline herda essa configuração, sem novo endpoint.

O piloto compara os candidatos com uma base opcional usando `deduplicar()`. Informa duplicados confirmados, registros sem correspondência com identidade e identidades pendentes. Não transforma falta de correspondência em imóvel novo e não certifica ganho de elegíveis sem enriquecimento e validação integrados.

## Verificação

Testes cobrem o recorte público, isolamento dos painéis, última praça incompleta/abaixo do corte, referências legadas e CNJs múltiplos, DV inválido, múltiplas matrículas, correspondência por identidade extraída separadamente pelos adaptadores Mega e Leilão Imóvel, paginação, limites, falha parcial, cache histórico, exportação e relatório do piloto bloqueado.

Verificação final da suíte completa: **150 passaram, incluindo os 18 testes da nova fonte, e duas falharam**. Ambas foram reproduzidas carregando em memória o `coletor/main.py` de HEAD, sem as mudanças desta integração:

- `test_placeholder_de_autor_nao_comprova_polo_ativo`: revalidação aceita autor “Não informado”.
- `test_edital_recupera_cnj_e_minimo_antes_de_exportar`: cenário permanece em Revisar em vez de Mapeamento.

Essas falhas existentes não foram alteradas nesta entrega. Não houve promoção de imóveis para compensar o bloqueio da nova fonte.
