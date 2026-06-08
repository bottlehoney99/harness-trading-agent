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
$pidFile = Join-Path $artifacts "agent_service.pid"
$heartbeatFile = Join-Path $artifacts "agent_heartbeat.json"

if (-not (Test-Path $pidFile)) {
    Write-Host "프로세스 ID 파일이 없습니다. 에이전트가 실행 중이 아닐 수 있습니다."
    exit 1
}

$agentPid = Get-Content $pidFile | Select-Object -First 1
$process = Get-Process -Id $agentPid -ErrorAction SilentlyContinue
if (-not $process) {
    Write-Host "저장된 프로세스 ID에 해당하는 실행 프로세스가 없습니다: $agentPid"
    exit 1
}

Write-Host "24시간 상주 에이전트가 실행 중입니다."
Write-Host "프로세스 ID: $agentPid"
if (Test-Path $heartbeatFile) {
    Get-Content $heartbeatFile -Encoding utf8
}

