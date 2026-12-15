# Coleta direta da Mega — 14/12/2026

## Funcionamento implementado

A busca pública fixa mínimo de R$ 2 milhões, remove o teto de preço e preserva tipos e demais filtros nas páginas seguintes. O modo HTTP permanece disponível; `--mega-navegador` usa Playwright com Edge/Chromium em contexto isolado, sem API, login, perfil pessoal, proxy, modificação de identidade ou solução de captcha. Verifica robots.txt e interrompe bloqueios ou desafios humanos.

O HTTP comum retornou 403 na consulta de robots.txt. A navegação normal pelo Edge conseguiu consultar a política e carregar o catálogo e os anúncios. O resultado não depende de ignorar o bloqueio HTTP, reutilizar sessão autenticada ou contornar captcha.

As capturas são arquivadas como HTML renderizado. São extraídos CNJ, partes anunciadas, vara, endereço/cidade, descrição/objeto, status, datas e mínimos de cada etapa e links de documentos. Rótulos adicionais como controle, fórum, leiloeiro, avaliação, incremento e lances ficam nas evidências `anuncio:<campo>` e no JSON `qualificacao.anuncio_padronizado`. Categoria deriva da rota pública do imóvel. Registro/matrícula e link oficial do processo são preservados quando identificados explicitamente.

O preço é lido exclusivamente do painel `.summary-info` do lote, isolando recomendações e outros lotes do mesmo leilão. A maior etapa anunciada é a última, inclusive a terceira. Uma etapa incompleta não herda valor da anterior nem da avaliação. O painel com uma única Data/mínimo é registrado como etapa única. O CNJ alimenta as consultas DJEN/TJSP e a qualificação antes da classificação e do Excel.

## Resultado da execução real

- 47 anúncios Mega coletados sem erro no catálogo/detalhes, contra dez itens entregues pelo Actor na rodada anterior.
- Primeira rodada da Mega isolada confirmou sete elegíveis; depois da correção do painel e etapa única, a consolidação confirmou oito imóveis Mega, cinco Zuk e dois Grupo Lance: 15 mapeados.
- Fontes integradas coletaram 803 registros antes da consolidação: Grupo Lance 80, Mega 47, Zuk 427, PublicJud 124 e DJEN 125. Resultado: 15 mapeados, 224 em revisão, 559 descartados.
- DJEN: 277 enriquecimentos, sem erros registrados. TJSP: 150 consultas por processo, sem erros registrados; isso não significa acesso integral a todos os autos.
- PDF: 262 tentativas de documentos distintos e 47 falhas de acesso, com URLs e causas nas pendências. Falha de recuperação não é tratada como prova de ausência de risco.
- Nenhum novo Actor Apify foi executado. Gecko teve limite de novas chamadas igual a zero, usando dados Zuk já arquivados.
- `output/coleta_sites_diretos_20261214.xlsx` e `output/coleta_sites_diretos_20261214/checklists_preliminares.pdf` foram gerados automaticamente. O PDF abrange 184 processos de mapeados e candidatos em revisão, em 737 páginas; não são 184 imóveis elegíveis.

A conferência final reprocessou as mesmas capturas renderizadas e respostas públicas arquivadas com os campos adicionais de categoria, matrícula e links, gerando `output/coleta_sites_diretos_final_20261214.xlsx`. Preservou os 15 mapeados, 224 em revisão e 559 descartados. Essa conferência não foi uma nova consulta ao portal; o acesso real foi realizado na rodada anterior descrita acima. Os checklists finais são exportados na pasta de mesmo nome.

O lote J129939 da imagem foi lido, mas permaneceu descartado pela natureza processual fora do escopo. O anúncio judicial e o valor acima do corte não dispensam execução ou cumprimento de sentença.

## Reprodução

Instalar `requirements-navegador.txt` no ambiente virtual. Em Windows com Edge instalado, nenhuma API key adicional ou download de navegador é necessário. Para outro canal, definir `MEGA_BROWSER_CHANNEL`.

`python -m coletor.main --fonte mega --mega-navegador --triangular --paginas 100 --pdf-max 200 --tjsp-max-processos 100 --saida output/mega_direto.xlsx`

`scripts/coletar_sites.ps1` executa o fluxo integrado, com Zuk somente em cache. O cache renderizado pode ser reprocessado com `--offline` e o coletor HTTP padrão; não se combina `--offline` com navegador ativo. A rotina não transforma execução offline em atualização do portal.

## Validação

88 testes passaram, incluindo o exemplo de três praças, preço ausente na terceira, separação da avaliação, painel de lote relacionado, etapa única e preservação do filtro na paginação. A navegação final pelo Edge foi confirmada no site real com as verificações de política e bloqueio habilitadas.

A meta de 25 ainda não foi atingida. Faltam dez imóveis confirmados. Registros em revisão continuam dependendo das fontes e evidências específicas apontadas pela fila operacional.
