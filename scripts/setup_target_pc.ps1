[CmdletBinding()]
param(
    [string]$RepoRoot,
    [string]$Model = "llama3.1:8b",
    [switch]$SkipModelPull,
    [switch]$InstallStartupTask
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$OutputEncoding = [Console]::OutputEncoding

if (-not $RepoRoot) {
    $RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
}

Push-Location $RepoRoot
try {
    Write-Host "대상 PC 실행 환경을 확인합니다."

    $python = Get-Command python -ErrorAction Stop
    $ollama = Get-Command ollama -ErrorAction Stop
    Write-Host "Python: $($python.Source)"
    Write-Host "Ollama: $($ollama.Source)"

    if (-not $SkipModelPull) {
        Write-Host "로컬 LLM 모델을 준비합니다: $Model"
        & ollama pull $Model
        if ($LASTEXITCODE -ne 0) {
            throw "Ollama 모델 준비에 실패했습니다. 종료 코드: $LASTEXITCODE"
        }
    }

    Write-Host "프로그램 테스트를 실행합니다."
    & python -m unittest discover -s tests
    if ($LASTEXITCODE -ne 0) {
        throw "테스트에 실패했습니다. 종료 코드: $LASTEXITCODE"
    }

    if ($InstallStartupTask) {
        & powershell -NoProfile -ExecutionPolicy Bypass `
            -File scripts\install_24h_startup_task.ps1 `
            -RepoRoot $RepoRoot
        if ($LASTEXITCODE -ne 0) {
            throw "자동 시작 작업 등록에 실패했습니다. 종료 코드: $LASTEXITCODE"
        }
    }

    Write-Host "대상 PC 준비가 완료되었습니다."
    Write-Host "상주 에이전트 시작 명령:"
    Write-Host "powershell -NoProfile -ExecutionPolicy Bypass -File scripts\start_24h_agent.ps1 -RunNow"
}
finally {
    Pop-Location
}

