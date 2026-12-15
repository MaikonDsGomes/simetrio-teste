param(
    [string]$Saida = 'output/coleta_ampliada.xlsx',
    [string]$Historico = '',
    [string]$DatasetMega = '',
    [string]$ActorMega = '',
    [string]$InputMega = '',
    [int]$ChamadasGecko = 97,
    [int]$ResultadosMega = 3000,
    [double]$TetoApifyUsd = 2
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) { throw 'Execute scripts/preparar.ps1 para instalar o ambiente.' }
if ($ChamadasGecko -gt 0) {
    & '.\.venv\Scripts\python.exe' -c "import os,sys,coletor; sys.exit(0 if os.getenv('GECKO_API_KEY') else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'Preencha GECKO_API_KEY no .env do projeto.' }
}
if (-not $DatasetMega) {
    & '.\.venv\Scripts\python.exe' -c "import os,sys,coletor; sys.exit(0 if os.getenv('APIFY_API_TOKEN') else 1)"
    if ($LASTEXITCODE -ne 0) { throw 'Preencha APIFY_API_TOKEN no .env ou informe -DatasetMega.' }
}
$collectorArgs = @(
    '-u', '-m', 'coletor.main', '--triangular', '--segundo-grau',
    '--paginas', '100', '--pdf-max', '500', '--tjsp-max-processos', '150',
    '--djen-max-buscas-lote', '100', '--djen-dias', '365', '--djen-paginas', '1000',
    '--zuk-api', '--zuk-pdp', '--gecko-sem-cache', '--gecko-max-chamadas', "$ChamadasGecko",
    '--mega-apify', '--mega-apify-max-resultados', "$ResultadosMega",
    '--mega-apify-teto-usd', $TetoApifyUsd.ToString([Globalization.CultureInfo]::InvariantCulture),
    '--saida', $Saida
)
if ($Historico) { $collectorArgs += @('--historico', $Historico) }
if ($DatasetMega) { $collectorArgs += @('--mega-apify-dataset', $DatasetMega) }
if ($ActorMega) { $collectorArgs += @('--mega-apify-actor', $ActorMega) }
if ($InputMega) { $collectorArgs += @('--mega-apify-input', $InputMega) }
& "$projectRoot/.venv/Scripts/python.exe" @collectorArgs
if ($LASTEXITCODE -ne 0) { throw "Coleta terminou com código $LASTEXITCODE" }
