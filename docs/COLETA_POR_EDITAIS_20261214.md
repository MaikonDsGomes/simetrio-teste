# Coleta a partir dos editais

## Implementação

1. `coletor/fontes/publicjud.py`: conector público sem chave, cadastrado em FONTES e incluído em `--fonte todas`. Consulta os formulários observados de editais futuros de SP, combina termos e elimina URLs repetidas. Segue a paginação publicada. Lê conteúdo, CNJ explicitamente rotulado, partes, vara, município e anexos. Não usa datas do resumo como confirmação de calendário nem confunde citações jurisprudenciais com o processo principal. Vários imóveis ainda não individualizados seguem em revisão.
2. `coletor/fontes/djen.py`: descoberta não exige valor literal de R$ 2 milhões, admitindo editais com preço por percentual ou em anexo. Isso amplia candidatos; não altera o corte aplicado na classificação final.
3. `coletor/descoberta.py`: recupera anúncios a partir de URLs específicas publicadas nos editais. Restringe a hosts e rotas dos conectores implementados. Não segue homepage ou domínio parecido. O limite é parametrizável por `--anuncios-via-editais-max`.
4. `coletor/prioridade.py`: ordena candidatos pela situação de seleção, mínimo acima do corte, quantidade de lacunas e disponibilidade de documentos. Orienta a fila de revisão para o edital ou consulta de processo apropriada. Não muda elegibilidade.
5. `coletor/main.py`: compartilha download e extração de PDF por URL dentro da execução. Mantém interpretação e evidência individual por imóvel, preservando falhas e limites. Grupo Lance reconhece links de edital pelo rótulo ou caminho, incluindo links sem sufixo `.pdf`.
6. `coletor/documentos.py`: reconhece cabeçalho Classe/Assunto, fase de cumprimento de sentença, descrição BEM, matrícula plural e calendários com “De ... até ...”. Não transforma avaliação a atualizar em preço confirmado.
7. Mega Apify: Actor e input JSON configuráveis. O mesmo token Apify pode ser usado em outro Actor autorizado; o contrato de entrada e os campos de saída devem ser conferidos. Não foi escolhido nem executado outro Actor automaticamente. O diagnóstico anterior confirmou que o Actor atual retornou dez itens apesar do limite de 3.000.
8. `coletor/triangulacao.py`: preserva a fonte real da publicação. Um edital PublicJud não é registrado como uma publicação oficial DJEN.
9. HTTP não repete respostas permanentes 4xx de documento ausente; 401/403/429 continuam interrompendo o host conforme o mecanismo já existente.

## Execução e validação

Consulta real PublicJud executada sem login e sem chave. Retornou 124 editais, em três consultas, com 126 chamadas HTTP novas no catálogo e detalhes. A primeira rodada limitada processou 100 PDFs e 60 consultas TJSP, gerando `output/publicjud_primeira_coleta_20261214.xlsx`. Essa rodada isolada não confirmou imóveis elegíveis. Os limites, resultados e lacunas estão nas abas de execução e revisão e nos arquivos de evidências.

A consolidação com as fontes anteriores é um reprocessamento offline das respostas arquivadas, incluindo os editais novos. Não representa uma nova atualização integral dos demais portais. Documentos e consultas ausentes no cache permanecem pendentes, com motivos explícitos.

Resultado final validado em `output/coleta_editais_final_20261214.xlsx`: 766 registros coletados antes de consolidação, sete mapeados, 225 em revisão e 529 descartados. A descoberta DJEN passou de 24 para 125 candidatos com a retirada do filtro prematuro de preço literal. Não foram recuperados anúncios específicos adicionais nessa rodada. O checklist automático contém 171 processos de imóveis mapeados e candidatos em revisão, em 685 páginas, em `output/coleta_editais_final_20261214/checklists_preliminares.pdf`; não são 171 imóveis elegíveis. A execução offline registrou 184 falhas de recuperação/consulta que precisam ser avaliadas pelas respectivas pendências antes de tratar a qualificação como completa. O validador do XLSX confirmou as contagens e a soma de mínimos de R$ 39.437.579,57.

81 testes passaram na suíte completa, incluindo descoberta sem preço literal, recuperação de conteúdo e PDF PublicJud, prioridade por dados disponíveis, rejeição de domínios imitadores e leitura de classe/objeto sem presumir preço. A alteração posterior da prioridade foi validada pelos cinco testes focados do fluxo de editais.

## Uso

`python -m coletor.main --fonte publicjud --triangular --paginas 30 --pdf-max 300 --tjsp-max-processos 100 --saida output/publicjud.xlsx`

Para o fluxo completo com chaves existentes, usar `scripts/coletar_ampliado.ps1`. Não é necessária uma API key PublicJud. Para trocar o fornecedor da Mega, informar `--mega-apify-actor autor/nome --mega-apify-input input.json`; validar primeiro o schema e o contrato de saída. O corte da última etapa, o objeto e os demais critérios continuam sendo conferidos no coletor.
