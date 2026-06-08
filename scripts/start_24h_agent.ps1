[CmdletBinding()]
param(
    [string]$RepoRoot,
    [string]$Python,
    [string]$Model = "llama3.1:8b",
    [string]$OllamaUrl = "http://localhost:11434/api/chat",
    [switch]$WithoutLocalLlm,
    [switch]$LiveNews,
    [switch]$RunNow
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}
if (-not $Python) {
    $Python = if ($env:PYTHON_PATH) { $env:PYTHON_PATH } else { "python" }
}

$artifacts = Join-Path $RepoRoot "artifacts"
$pidFile = Join-Path $artifacts "agent_service.pid"
$stopFile = Join-Path $artifacts "STOP_AGENT"
New-Item -ItemType Directory -Force -Path $artifacts | Out-Null

if (Test-Path $pidFile) {
    $existingPid = (Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($existingPid -and (Get-Process -Id $existingPid -ErrorAction SilentlyContinue)) {
        Write-Host "24시간 상주 에이전트가 이미 실행 중입니다. 프로세스 ID: $existingPid"
        exit 0
    }
}

if (Test-Path $stopFile) {
    Remove-Item -LiteralPath $stopFile -Force
}

$arguments = @(
    "-m", "trade_agent", "service-run",
    "--repo-root", ".",
    "--model", $Model,
    "--ollama-url", $OllamaUrl
)
if ($WithoutLocalLlm) {
    $arguments += "--without-local-llm"
}
if ($LiveNews) {
    $arguments += "--live-news"
}
if ($RunNow) {
    $arguments += "--run-now"
}

$process = Start-Process `
    -FilePath $Python `
    -ArgumentList $arguments `
    -WorkingDirectory $RepoRoot `
    -WindowStyle Hidden `
    -PassThru

Set-Content -LiteralPath $pidFile -Value $process.Id -Encoding ascii
Write-Host "24시간 상주 에이전트를 시작했습니다."
Write-Host "프로세스 ID: $($process.Id)"
Write-Host "상태 파일: $(Join-Path $artifacts 'agent_heartbeat.json')"
Write-Host "로그 파일: $(Join-Path $artifacts 'agent_service.log')"
