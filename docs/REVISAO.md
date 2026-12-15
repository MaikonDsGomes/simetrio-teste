# Revisão humana e retomada

O coletor cria `revisao_campos.csv` com cabeçalho. Copie esse arquivo para registrar a conferência ou acrescente linhas com editor de CSV. Use UTF-8; números decimais usam ponto e datas ISO usam o horário de São Paulo.

## Colunas

| Coluna | Preenchimento |
|---|---|
| processo | CNJ no formato completo; delimita o processo |
| url_bem | URL de um dos anúncios associados ao bem; obrigatória para campos do imóvel |
| campo | cidade, processo, natureza, classe, objeto, autor, reu, vara, matricula, cartorio, identidade, status, minimo_ultima, data_ultima, numero_ultima ou checklist:NOME DO CAMPO |
| valor | Valor confirmado; mínimo decimal, data ISO e número de praça inteiro positivo |
| estado | Identificado, Não identificado, Conflitante, Não confirmado após migração, Não aplicável ou Pendente |
| fonte / url_fonte | Nome da fonte e URL pública que sustenta a resposta |
| pagina | Página do documento, quando aplicável, contando a partir de 1 |
| data_ato / tipo_ato | Data e tipo da decisão, publicação, edital ou consulta |
| conferido_em | Data/hora ISO da conferência efetiva, por exemplo AAAA-MM-DDThh:mm:ss |
| responsavel | Nome/identificação de quem conferiu |
| acao | confirmar, resolver ou registrar |
| justificativa | Trecho ou explicação específica da conferência |

`confirmar` aplica o valor e preserva as demais evidências. `resolver` aplica o valor e marca as evidências anteriores do mesmo campo como superadas por revisão, sem apagá-las. Conflitos em outros campos continuam bloqueando a contagem. `registrar` adiciona evidência sem substituir o dado do imóvel. A ordem das decisões segue a data/hora da conferência.

Para confirmar o objeto, informe se o edital oferta o imóvel inteiro, fração ideal ou direitos e a extensão correspondente. O mínimo precisa corresponder a esse objeto. Identidade alternativa deve informar endereço/unidade ou outra referência pública suficiente, com prova; não use apenas o CNJ.

Para preencher o checklist, use, por exemplo, `checklist:Último valor homologado`; inclua valor, data-base, ato homologatório e pagamentos posteriores identificados. Não use o preço de avaliação ou o valor da causa como saldo devedor. Campos não encontrados permanecem não identificados. N/A exige justificativa de inaplicabilidade.

Depois execute novamente com o mesmo CSV e caminho de saída novo. As consultas podem ser reaproveitadas com `--offline` no dia em que foram arquivadas. Evidência histórica permanece histórica. Para casos migrados, faça a conferência no sistema de destino indicado na consulta unificada e registre a limitação se não houver acesso público.

Nunca registre uma conferência que não ocorreu. A existência de ficha não significa qualificação jurídica completa. Divergências ou atos associados ao bem exigem conferir qual informação continua vigente.
