param([string]$ScenarioId = "DEMO-001", [string]$Port = "8080")

Write-Host "Running scenario $ScenarioId on port $Port..."

try {
    $r = Invoke-RestMethod -Method POST `
        -Uri "http://localhost:$Port/api/workflows/loan" `
        -ContentType "application/json" `
        -Body "{`"scenario_id`":`"$ScenarioId`"}" `
        -TimeoutSec 300

    Write-Host ""
    Write-Host "===== WORKFLOW COMPLETE =====" -ForegroundColor Cyan
    Write-Host "DECISION   : $($r.final_decision)" -ForegroundColor $(if ($r.final_decision -eq 'APPROVE') {'Green'} elseif ($r.final_decision -like '*ESCALATE*') {'Yellow'} else {'Red'})
    Write-Host "CONFIDENCE : $([math]::Round($r.confidence * 100))%"
    Write-Host "AGENTS     : $($r.agents_invoked)"
    Write-Host "DURATION   : $($r.total_duration_ms)ms"
    Write-Host "RUN ID     : $($r.run_id)"
    Write-Host ""
    Write-Host "CUSTOMER EXPLANATION:" -ForegroundColor Cyan
    Write-Host $r.customer_explanation
    Write-Host ""
    Write-Host "CONDITIONS : $($r.conditions -join ', ')"
    Write-Host "RISK       : $($r.risk_summary | ConvertTo-Json -Compress)"
    Write-Host ""
    Write-Host "Dashboard  : http://localhost:$Port/workflows/$($r.run_id)"
}
catch {
    $body = $_.ErrorDetails.Message
    Write-Host "ERROR: $body" -ForegroundColor Red
    Write-Host $_.Exception.Message -ForegroundColor DarkRed
}
