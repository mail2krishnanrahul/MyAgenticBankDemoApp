param([int]$Port = 9000)

# Kill anything on the target port
Write-Host "Checking port $Port..." -ForegroundColor Yellow
$entries = netstat -ano | Select-String ":${Port}.*LISTENING"
foreach ($entry in $entries) {
    $procId = $entry.ToString().Trim().Split()[-1]
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($proc) {
        Stop-Process -Id $procId -Force
        Write-Host "  Stopped: $($proc.ProcessName) (PID $procId)"
    }
}
Start-Sleep -Seconds 2

# Start server
Write-Host "Starting server on port $Port..." -ForegroundColor Cyan
$proc = Start-Process -PassThru -NoNewWindow -FilePath "py" `
    -ArgumentList "-m uvicorn app.main:app --host 0.0.0.0 --port $Port" `
    -WorkingDirectory "C:\MyProjects\AgenticBank"

Start-Sleep -Seconds 6

try {
    $h = Invoke-RestMethod "http://localhost:$Port/api/health" -TimeoutSec 5
    Write-Host "Server ready on port $Port" -ForegroundColor Green
    Write-Host "  API key : $($h.api_key_configured)"
    Write-Host "  Database: $($h.database)"
    Write-Host "  Dashboard: http://localhost:$Port"
} catch {
    Write-Host "Server not responding: $($_.Exception.Message)" -ForegroundColor Red
}
