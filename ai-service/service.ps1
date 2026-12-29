# Usage: .\ai-service\service.ps1 start|stop|status
param([Parameter(Mandatory)][ValidateSet('start', 'stop', 'status')][string]$Action)
$ErrorActionPreference = 'Stop'
$pidFile = "$PSScriptRoot\service.pid"
$port = if ($env:SEEK_PORT) { $env:SEEK_PORT } else { 8787 }

function Get-Service-Process {
    if (-not (Test-Path $pidFile)) { return $null }
    # The start time guards against an unrelated process that was given the same id later.
    $id, $started = Get-Content $pidFile
    $process = Get-Process -Id $id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.Ticks -eq [long]$started) { return $process }
    return $null
}

function Get-Health {
    try { return Invoke-RestMethod "http://127.0.0.1:$port/health" -TimeoutSec 3 } catch { return $null }
}

switch ($Action) {
    'start' {
        if (Get-Health) { 'Already running.'; exit 0 }
        if (Get-Service-Process) { 'Already starting.'; exit 0 }
        $process = Start-Process "$PSScriptRoot\.venv\Scripts\python.exe" "`"$PSScriptRoot\server.py`"" `
            -WindowStyle Hidden -PassThru -RedirectStandardError "$PSScriptRoot\service.log"
        $process.Id, $process.StartTime.Ticks | Set-Content $pidFile
        foreach ($i in 1..300) {
            if (Get-Health) { "Ready on http://127.0.0.1:$port"; exit 0 }
            if ($process.HasExited) { break }
            Start-Sleep 1
        }
        Get-Content "$PSScriptRoot\service.log" -Tail 20
        'The service did not start. The full log is ai-service\service.log.'
        exit 1
    }
    'stop' {
        $process = Get-Service-Process
        # The venv launcher runs Python as a child, so the whole tree has to end.
        if ($process) { taskkill /PID $process.Id /T /F | Out-Null; 'Stopped.' } else { 'Not running.' }
        if (Test-Path $pidFile) { Remove-Item $pidFile }
    }
    'status' {
        $health = Get-Health
        if ($health) { $health | ConvertTo-Json } else { 'Not running.'; exit 1 }
    }
}
