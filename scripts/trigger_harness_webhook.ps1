[CmdletBinding()]
param(
    [string]$WebhookUrl,
    [ValidateSet("daily", "weekly", "monthly", "all")]
    [string]$BriefingPeriod = "all",
    [switch]$UseLocalLlm,
    [switch]$LiveNews,
    [switch]$ApprovePaperOrders
)

$ErrorActionPreference = "Stop"

if (-not $WebhookUrl) {
    $WebhookUrl = $env:HARNESS_CUSTOM_TRIGGER_URL
}
if (-not $WebhookUrl) {
    throw "WebhookUrl or HARNESS_CUSTOM_TRIGGER_URL is required"
}

$payload = @{
    event_type = "trading_cycle"
    requested_at = (Get-Date).ToString("o")
    briefing_period = $BriefingPeriod
    use_local_llm = [bool]$UseLocalLlm
    live_news = [bool]$LiveNews
    approve_paper_orders = [bool]$ApprovePaperOrders
}

$body = $payload | ConvertTo-Json -Depth 10
Invoke-RestMethod -Method Post -Uri $WebhookUrl -ContentType "application/json" -Body $body

