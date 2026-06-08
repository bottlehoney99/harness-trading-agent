[CmdletBinding()]
param(
    [string]$RepoRoot,
    [string]$Python,
    [string]$Data = "data/sample_kr_prices.csv",
    [string]$News = "data/sample_news.json",
    [string]$UniverseFile = "data/universe_kr_sample.csv",
    [string[]]$Universe = @("kospi200", "kosdaq150"),
    [string[]]$Symbols = @(),
    [double]$InitialCash = 1000000,
    [double]$CapitalLimit = 1000000,
    [double]$MaxTradeNotional = 300000,
    [double]$MaxPositionNotional = 350000,
    [int]$MaxOrders = 2,
    [ValidateSet("daily", "weekly", "monthly", "all")]
    [string]$BriefingPeriod = "all",
    [string]$Model = "llama3.1:8b",
    [string]$OllamaUrl = "http://localhost:11434/api/chat",
    [string]$OutputDir = "artifacts",
    [switch]$UseLocalLlm,
    [switch]$LiveNews,
    [switch]$ApprovePaperOrders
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
if (-not [System.IO.Path]::IsPathRooted($OutputDir)) {
    $OutputDir = Join-Path $RepoRoot $OutputDir
}

New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
$timestamp = Get-Date -Format "yyyyMMdd_HHmmss"
$outputJson = Join-Path $OutputDir "harness_cycle_$timestamp.json"

Push-Location $RepoRoot
try {
    $argsList = @(
        "-m", "trade_agent", "harness-run",
        "--data", $Data,
        "--news", $News,
        "--universe-file", $UniverseFile,
        "--initial-cash", "$InitialCash",
        "--capital-limit", "$CapitalLimit",
        "--max-trade-notional", "$MaxTradeNotional",
        "--max-position-notional", "$MaxPositionNotional",
        "--max-orders", "$MaxOrders",
        "--briefing-period", $BriefingPeriod,
        "--output-json", $outputJson
    )

    if ($Universe.Count -gt 0) {
        $argsList += "--universe"
        foreach ($item in $Universe) {
            $argsList += $item
        }
    }
    if ($Symbols.Count -gt 0) {
        $argsList += "--symbols"
        foreach ($symbol in $Symbols) {
            $argsList += $symbol
        }
    }
    if ($UseLocalLlm) {
        $argsList += "--use-local-llm"
        $argsList += "--model"
        $argsList += $Model
        $argsList += "--ollama-url"
        $argsList += $OllamaUrl
    }
    if ($LiveNews) {
        $argsList += "--live-news"
    }
    if ($ApprovePaperOrders) {
        $argsList += "--approve-paper-orders"
    }

    Write-Host "트레이딩 에이전트 실행 경로: $RepoRoot"
    Write-Host "JSON 결과 파일: $outputJson"
    & $Python @argsList
    if ($LASTEXITCODE -ne 0) {
        throw "트레이딩 에이전트 실행 실패. 종료 코드: $LASTEXITCODE"
    }

    Write-Host "HARNESS_OUTPUT_JSON=$outputJson"
}
finally {
    Pop-Location
}
