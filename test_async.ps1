param([string]$Port = "8080", [string]$ScenarioId = "DEMO-002")

Write-Host "Testing async endpoint with $ScenarioId..." -ForegroundColor Cyan

$body = '{"scenario_id":"' + $ScenarioId + '"}'
$start = Get-Date

try {
    $r = Invoke-RestMethod -Method POST `
        -Uri "http://localhost:$Port/api/workflows/loan" `
        -ContentType "application/json" `
        -Body $body `
        -TimeoutSec 10

    $elapsed = [math]::Round(((Get-Date) - $start).TotalMilliseconds)
    Write-Host "Response in ${elapsed}ms" -ForegroundColor Green
    Write-Host "Status : $($r.status)"
    Write-Host "Run ID : $($r.run_id)"
    Write-Host "Message: $($r.message)"
    Write-Host ""

    if ($r.run_id) {
        Write-Host "Polling every 5s for up to 10 minutes..." -ForegroundColor Yellow
        $maxWait = 600
        $waited = 0
        while ($waited -lt $maxWait) {
            Start-Sleep -Seconds 5
            $waited += 5
            $wf = Invoke-RestMethod "http://localhost:$Port/api/workflows/$($r.run_id)"
            Write-Host "  [${waited}s] status=$($wf.status) | decision=$($wf.final_decision) | agents=$($wf.total_agents_invoked)"
            if ($wf.status -ne "RUNNING") {
                $color = if ($wf.final_decision -eq 'APPROVE') {'Green'} elseif ($wf.final_decision -like '*ESCALATE*') {'Yellow'} else {'Red'}
                Write-Host ""
                Write-Host "DONE: $($wf.final_decision)" -ForegroundColor $color
                Write-Host "Open: http://localhost:$Port/workflows/$($r.run_id)"
                break
            }
        }
    }
} catch {
    Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red
    if ($_.ErrorDetails.Message) {
        Write-Host "DETAIL: $($_.ErrorDetails.Message)" -ForegroundColor DarkRed
    }
}
