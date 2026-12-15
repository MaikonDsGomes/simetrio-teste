# SDD — Correção da regra de última praça

Status: aprovado para implementação.

## Decisão

O corte de R$ 2.000.000,00 deve ser aplicado ao lance mínimo da última etapa efetivamente anunciada para o imóvel.

Quando existir somente uma etapa anunciada, essa etapa é simultaneamente a 1ª praça e a última praça. Uma praça única com lance mínimo igual ou superior ao corte não pode ser excluída por ser “apenas a primeira praça”.

## Regra operacional

- Uma única praça (`numero = 1`): usar seu lance mínimo como lance mínimo da última praça.
- Duas ou mais praças anunciadas: usar a praça de maior número anunciada.
- Se a etapa de maior número existir, mas estiver sem valor ou data, preservá-la e encaminhar o lote para revisão; não recuar automaticamente para a primeira.
- Primeira praça acima do corte e segunda praça abaixo do corte: descartar pelo valor da última praça, com motivo objetivo.
- Praça única acima do corte: não descartar por ser a primeira; aplicar os demais critérios normalmente.
- “Última praça” não significa necessariamente “segunda praça”.

## Revogação de exclusões históricas

Revogar a exclusão quando o reprocessamento confirmar que:

1. havia somente uma praça efetivamente anunciada;
2. o lance mínimo dessa praça era igual ou superior a R$ 2.000.000,00;
3. a exclusão teve como único fundamento exigir uma segunda praça ou tratar a primeira como insuficiente;
4. não existe outro motivo objetivo de descarte, como localização, natureza, Fazenda Pública no polo ativo, execução fiscal, status encerrado/cancelado, data vencida ou duplicidade.

Registrar a decisão anterior e a nova decisão com o texto:

`Exclusão revogada: praça única considerada como última praça; lance mínimo de R$ X; evidência Y.`

## Não alteração de critérios

Esta correção não usa avaliação, valor da causa, débito ou preço de outro lote; não transforma uma segunda praça abaixo do corte em elegível; não presume uma segunda praça inexistente; e não dispensa evidência de valor, data, objeto, identidade, localização, natureza judicial e status válido.

## Implementação e testes

O modelo explicita `praca_unica`. `ultima_praca` seleciona a etapa anunciada de maior número e documenta que, com uma única etapa, a 1ª é também a última. A decisão elegível registra essa interpretação.

Foram adicionados testes para praça única acima do corte e para primeira praça acima/segunda abaixo do corte. Também permanece o teste de etapa posterior sem data/valor, que impede recuo silencioso para a primeira.

## Critério de aceite

Nenhum imóvel será contado sem as evidências mínimas do desafio. A correção apenas remove o falso requisito de que toda última praça precise ser uma segunda praça.
