$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) { throw "Rode scripts\preparar.ps1 primeiro." }
& ".\.venv\Scripts\python.exe" -m celery -A api.celery_app:celery_app worker --pool=solo --loglevel=INFO
