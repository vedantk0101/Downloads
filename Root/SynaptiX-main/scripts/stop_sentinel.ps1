# Stops running SENTINEL backend, companion, and frontend processes
$ErrorActionPreference = "SilentlyContinue"
foreach ($port in 8765, 8000, 5173) {
    $conns = Get-NetTCPConnection -LocalPort $port -State Listen
    foreach ($c in $conns) {
        Stop-Process -Id $c.OwningProcess -Force
        Write-Host "Stopped process $($c.OwningProcess) on port $port"
    }
}
Write-Host "SENTINEL services stopped." -ForegroundColor Green
