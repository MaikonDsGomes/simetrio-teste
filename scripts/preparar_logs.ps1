param([string]$LogDir = "logs")
$ErrorActionPreference = "Stop"
$projectRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$target = [IO.Path]::GetFullPath((Join-Path $projectRoot $LogDir))
if (-not $target.StartsWith($projectRoot + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw "A pasta de logs precisa estar dentro do projeto para este script."
}
New-Item -ItemType Directory -Force -Path $target | Out-Null
$identity = [Security.Principal.WindowsIdentity]::GetCurrent().User
if ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Pasta de logs nao pode ser um link." }
& icacls.exe $target /reset | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel preparar as permissoes da pasta." }
$userGrant = '*' + $identity.Value + ':(OI)(CI)F'
& icacls.exe $target /grant:r $userGrant '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel conceder acesso a conta do servico." }
& icacls.exe $target /inheritance:r | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Nao foi possivel remover permissoes herdadas." }
Write-Output "Pasta de logs protegida para o usuario atual, SYSTEM e administradores."
