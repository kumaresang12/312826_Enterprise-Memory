param(
    [string]$BaseUrl = "http://localhost:8000"
)

$scenarios = @(
    @{ scenario = "cold"; cache_mode = "none"; parallel = $false; requests = 100; concurrency = 10 },
    @{ scenario = "warm_full"; cache_mode = "full"; parallel = $false; requests = 100; concurrency = 10 },
    @{ scenario = "partial_rag"; cache_mode = "rag"; parallel = $false; requests = 100; concurrency = 10 },
    @{ scenario = "parallel_full"; cache_mode = "full"; parallel = $true; requests = 200; concurrency = 50 }
)

foreach ($scenario in $scenarios) {
    Write-Host "Running scenario: $($scenario.scenario)"
    $body = $scenario | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "$BaseUrl/load-test" -ContentType "application/json" -Body $body | Out-Null
}

Invoke-RestMethod -Method Get -Uri "$BaseUrl/analysis" | ConvertTo-Json -Depth 10
