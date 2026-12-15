$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
New-Item -ItemType Directory -Force -Path "output\scheduler" | Out-Null
& ".\.venv\Scripts\python.exe" -m celery -A api.celery_app:celery_app beat --loglevel=INFO --schedule "output\scheduler\celerybeat-schedule"
