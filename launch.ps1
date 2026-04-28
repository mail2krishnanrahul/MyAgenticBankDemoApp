param([string]$ScenarioId = "DEMO-001", [string]$Port = "8080")

Write-Host "Launching $ScenarioId..." -ForegroundColor Cyan

$body = '{"scenario_id":"' + $ScenarioId + '"}'
$r = Invoke-RestMethod -Method POST `
    -Uri "http://localhost:$Port/api/workflows/loan" `
    -ContentType "application/json" `
    -Body $body `
    -TimeoutSec 15

Write-Host ""
Write-Host "Workflow launched!" -ForegroundColor Green
Write-Host "Run ID : $($r.run_id)"
Write-Host "Status : $($r.status)"
Write-Host "Message: $($r.message)"
Write-Host ""
Write-Host "Watch it live:" -ForegroundColor Yellow
Write-Host "  http://localhost:$Port/workflows/$($r.run_id)"
Write-Host ""
Write-Host "Polling for result (agents running in background)..."

$maxWait = 300
$elapsed = 0
while ($elapsed -lt $maxWait) {
    Start-Sleep -Seconds 5
    $elapsed += 5
    $wf = Invoke-RestMethod "http://localhost:$Port/api/workflows/$($r.run_id)"
    $status = $wf.status
    $decision = $wf.final_decision
    Write-Host "  [${elapsed}s] status=$status decision=$decision agents=$($wf.total_agents_invoked)"
    if ($status -ne "RUNNING") {
        Write-Host ""
        $color = if ($decision -eq 'APPROVE') {'Green'} elseif ($decision -like '*ESCALATE*') {'Yellow'} else {'Red'}
        Write-Host "FINAL DECISION: $decision" -ForegroundColor $color
        Write-Host "Dashboard: http://localhost:$Port/workflows/$($r.run_id)"
        break
    }
}
