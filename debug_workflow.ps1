param([string]$Port = "8080")
Write-Host "Testing workflow..."
try {
    $r = Invoke-WebRequest -Method POST `
        -Uri "http://localhost:$Port/api/workflows/loan" `
        -ContentType "application/json" `
        -Body '{"scenario_id":"DEMO-001"}' `
        -TimeoutSec 300
    Write-Host "SUCCESS: $($r.Content.Substring(0,500))"
}
catch {
    $stream = $_.Exception.Response.GetResponseStream()
    $reader = New-Object System.IO.StreamReader($stream)
    $body = $reader.ReadToEnd()
    Write-Host "STATUS: $($_.Exception.Response.StatusCode.value__)"
    Write-Host "BODY: $body"
}
