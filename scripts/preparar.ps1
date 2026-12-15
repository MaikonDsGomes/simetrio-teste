$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
if (-not (Test-Path -LiteralPath ".venv\Scripts\python.exe")) {
    python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw "Não foi possível criar o ambiente virtual." }
}
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.lock
if ($LASTEXITCODE -ne 0) { throw "Instalação de dependências falhou." }
& ".\.venv\Scripts\python.exe" -m pip install -r requirements-api.txt
if ($LASTEXITCODE -ne 0) { throw "Instalação das dependências da API falhou." }
& ".\.venv\Scripts\python.exe" -m pip check
if ($LASTEXITCODE -ne 0) { throw "Há dependências incompatíveis." }
Write-Output "Ambiente pronto. OCR opcional: .\.venv\Scripts\python.exe scripts\instalar_ocr.py"
