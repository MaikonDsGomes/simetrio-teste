param([string]$Saida = 'output/coleta_sites.xlsx')
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$collectorArgs = @(
    '-u', '-m', 'coletor.main', '--mega-navegador', '--triangular', '--segundo-grau',
    '--paginas', '100', '--pdf-max', '400', '--tjsp-max-processos', '150',
    '--djen-dias', '365', '--djen-paginas', '1000',
    '--zuk-api', '--zuk-pdp', '--gecko-max-chamadas', '0', '--saida', $Saida
)
& "$projectRoot/.venv/Scripts/python.exe" @collectorArgs
if ($LASTEXITCODE -ne 0) { throw "Coleta terminou com código $LASTEXITCODE" }
