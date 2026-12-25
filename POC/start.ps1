param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot\dev-tools.ps1"

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$frontend = Join-Path $PSScriptRoot 'frontend'
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
if (-not (Test-Path $python) -or -not (Test-Path $vite)) {
    throw 'Dependencies are missing. Run setup.ps1 first.'
}
Initialize-ProjectNode -Root $PSScriptRoot

if (Get-NetTCPConnection -State Listen -LocalPort 8000,5173 -ErrorAction SilentlyContinue) {
    throw 'Port 8000 or 5173 is already in use. Stop the existing server before launching Vision Studio.'
}

$backendProcess = $null
$frontendProcess = $null
function Wait-ForService {
    param([string]$Url, [System.Diagnostics.Process]$Process)
    for ($i = 0; $i -lt 40; $i++) {
        if ($Process.HasExited) { throw "Server exited before becoming ready: $Url" }
        try {
            $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch { Start-Sleep -Milliseconds 500 }
    }
    throw "Server did not start: $Url"
}

try {
    $backendProcess = Start-Process -FilePath $python -ArgumentList @('-m','uvicorn','backend.app.main:app','--host','127.0.0.1','--port','8000') -WorkingDirectory $PSScriptRoot -NoNewWindow -PassThru
    Wait-ForService 'http://127.0.0.1:8000/api/health' $backendProcess
    $node = (Find-Tool 'node.exe').Source
    $frontendProcess = Start-Process -FilePath $node -ArgumentList @('node_modules/vite/bin/vite.js','--host','127.0.0.1') -WorkingDirectory $frontend -NoNewWindow -PassThru
    Wait-ForService 'http://127.0.0.1:5173/api/health' $frontendProcess
    Write-Host 'Vision Studio is ready: http://127.0.0.1:5173' -ForegroundColor Green
    if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:5173' }
    Write-Host 'Press Ctrl+C to stop both servers.'
    while (-not $backendProcess.HasExited -and -not $frontendProcess.HasExited) {
        Start-Sleep -Seconds 1
    }
    Write-Warning 'One of the servers stopped.'
} finally {
    foreach ($process in @($frontendProcess, $backendProcess)) {
        if ($null -ne $process -and -not $process.HasExited) {
            Stop-Process -Id $process.Id -ErrorAction SilentlyContinue
        }
    }
}
