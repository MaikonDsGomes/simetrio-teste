param(
    [string]$Config = 'pipeline.json',
    [string]$Retomar = '',
    [string]$SomenteAnalise = '',
    [string]$Saida = '',
    [switch]$SomenteColeta,
    [switch]$Diagnostico
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')) { throw 'Execute scripts/preparar.ps1 uma vez para instalar o ambiente.' }
$pipelineArgs = @('-u', '-m', 'coletor.pipeline', '--config', $Config)
if ($Retomar) { $pipelineArgs += @('--retomar', $Retomar) }
if ($SomenteAnalise) { $pipelineArgs += @('--somente-analise', $SomenteAnalise) }
if ($Saida) { $pipelineArgs += @('--saida', $Saida) }
if ($SomenteColeta) { $pipelineArgs += '--somente-coleta' }
if ($Diagnostico) { $pipelineArgs += '--diagnostico' }
& '.\.venv\Scripts\python.exe' @pipelineArgs
if ($LASTEXITCODE -eq 2) { Write-Output 'Execução parcial. Excel e evidências preservados; conferir fontes e pendências de IA no relatório.'; exit 2 }
if ($LASTEXITCODE -ne 0) { throw "Pipeline terminou com código $LASTEXITCODE" }
