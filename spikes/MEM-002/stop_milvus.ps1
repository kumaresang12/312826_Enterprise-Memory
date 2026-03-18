# Stop Milvus Lite server and clear cache
Write-Host "Stopping Milvus Lite server..." -ForegroundColor Yellow

# Find and kill Milvus processes
$milvusProcesses = Get-Process | Where-Object {
    $_.ProcessName -like "*milvus*" -or 
    (Get-NetTCPConnection -LocalPort 19530 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess) -contains $_.Id
}

if ($milvusProcesses) {
    Write-Host "Found Milvus processes, stopping them..." -ForegroundColor Yellow
    $milvusProcesses | ForEach-Object {
        Write-Host "  Stopping process: $($_.ProcessName) (PID: $($_.Id))" -ForegroundColor Gray
        Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
    Write-Host "Milvus processes stopped." -ForegroundColor Green
} else {
    Write-Host "No Milvus processes found." -ForegroundColor Gray
}

# Check if port 19530 is still in use
$portInUse = Get-NetTCPConnection -LocalPort 19530 -ErrorAction SilentlyContinue
if ($portInUse) {
    Write-Host "Port 19530 is still in use. Attempting to free it..." -ForegroundColor Yellow
    $pid = $portInUse.OwningProcess
    Stop-Process -Id $pid -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 1
}

# Clean up PID file
$pidFile = "$env:APPDATA\milvus.io\milvus-server\2.2.16\run\standalone.pid"
if (Test-Path $pidFile) {
    Write-Host "Removing PID file..." -ForegroundColor Yellow
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# Clear Milvus cache completely
Write-Host "Clearing Milvus cache..." -ForegroundColor Yellow
Remove-Item -Path "$env:APPDATA\milvus.io" -Recurse -Force -ErrorAction SilentlyContinue
Write-Host "Milvus cache cleared!" -ForegroundColor Green

Write-Host ""
Write-Host "Cleanup complete!" -ForegroundColor Green
Write-Host ""
Write-Host "To restart Milvus, run:" -ForegroundColor Cyan
Write-Host "  venv\Scripts\milvus-server.exe --proxy-port 19530" -ForegroundColor White






