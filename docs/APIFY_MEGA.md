# Mega Leilões via Apify

O projeto possui um adaptador opcional para o Actor `joaosanti86/mega-leiloes-brasil-monitor`. A chave necessária é um token pessoal da Apify; a Mega Leilões não emite uma chave para esse Actor.

## Criar ou reutilizar o token

No Apify Console, abra **Settings → API & Integrations → Personal API tokens**. Crie um token com permissão para executar Actors e ler os datasets. A Apify mostra o valor completo uma única vez. Se você já criou o token, reutilize-o; não o envie por chat nem o grave no projeto.

## Executar no PowerShell

Na pasta do projeto, carregue o token na sessão atual usando o prompt oculto. O bloco abaixo não imprime o valor:

```powershell
$secureToken = Read-Host "Token pessoal da Apify" -AsSecureString
$tokenPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
try {
    $env:APIFY_API_TOKEN = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($tokenPointer)
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($tokenPointer)
}
```

Confira somente a presença da variável (sem revelar a chave):

```powershell
python -m coletor.diagnostico
```

O JSON deve mostrar `"apify_token_configurado": true`. Depois, execute o Actor com limite de resultados e teto de custo:

```powershell
.\.venv\Scripts\python.exe -m coletor.main --fonte mega --mega-apify --mega-apify-max-resultados 200 --mega-apify-teto-usd 1 --saida output/mega_apify_teste.xlsx
```

O conector envia filtros para imóveis, UF SP, tipo judicial, lotes abertos, preço atual mínimo de R$ 2 milhões e todos os estados de lances. O valor pode ser alterado por `--mega-apify-preco-minimo`. O Actor limita o máximo configurável a 3.000 resultados; a chamada do exemplo continua limitada a US$ 1 pela conta da Apify. A tarifa publicada para o Actor é US$ 2,50 por mil lotes encontrados; o valor efetivo depende da conta e da execução. O preço atual é só um filtro de candidatos. O coletor confirma elegibilidade pelo mínimo explícito da última praça, por exemplo `valorSegundaPraca`, e envia para revisão os itens sem esse valor. A flag `--mega-apify` é obrigatória para autorizar a chamada. Não combine com `--offline`.

## Interpretação

- `valorPrimeiraPraca`, `valorSegundaPraca` e respectivas datas são mapeados para etapas numeradas. Se faltar o mínimo da última etapa, ele permanece vazio; `precoAtual` não é usado como substituto.
- Número CNJ, matrícula e cartório são lidos dos campos próprios e, quando possível, da descrição pública do lote.
- PDFs são importados quando a saída do Actor trouxer URLs de edital/laudo/anexos reconhecidos pelo adaptador.
- O resultado ainda passa pelos filtros, deduplicação, TJSP/DJEN opcionais e revisão do coletor. O tipo “judicial” informado pelo Actor e seus campos não dispensam a conferência no edital e no processo.
- O ID e o link da execução ficam na aba Execução da planilha.

O token pode ser revogado em **Settings → API & Integrations**. A documentação da Apify recomenda usar o cabeçalho de autenticação em vez de colocar o token na URL: [tokens](https://docs.apify.com/account/api-tokens) e [API integration](https://docs.apify.com/integrations/api).
