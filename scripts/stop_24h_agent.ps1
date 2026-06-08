[CmdletBinding()]
param(
    [string]$RepoRoot
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

$artifacts = Join-Path $RepoRoot "artifacts"
$stopFile = Join-Path $artifacts "STOP_AGENT"
New-Item -ItemType Directory -Force -Path $artifacts | Out-Null
Set-Content -LiteralPath $stopFile -Value "stop" -Encoding ascii

Write-Host "중지 요청을 생성했습니다."
Write-Host "에이전트는 다음 상태 확인 주기에 안전하게 종료됩니다."

