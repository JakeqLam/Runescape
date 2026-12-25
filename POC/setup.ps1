$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
. "$PSScriptRoot\dev-tools.ps1"

Write-Host '[1/5] Checking development tools' -ForegroundColor Cyan
Ensure-Tool 'uv.exe' 'astral-sh.uv'
Ensure-Tool 'fnm.exe' 'Schniz.fnm'

Write-Host '[2/5] Synchronizing Python dependencies' -ForegroundColor Cyan
$pythonVersion = (Get-Content .python-version -Raw).Trim()
Invoke-Checked 'uv.exe' @('python', 'install', $pythonVersion)
Invoke-Checked 'uv.exe' @('sync', '--locked')
Invoke-Checked 'uv.exe' @('run', '--locked', 'python', '-c', "import cv2,numpy,fastapi,uvicorn,mss,sys; assert sys.version.split()[0] == '$pythonVersion'; print('Python:', sys.version.split()[0]); print('OpenCV:', cv2.__version__); print('NumPy:', numpy.__version__)")

Write-Host '[3/5] Synchronizing Node.js runtime' -ForegroundColor Cyan
Initialize-ProjectNode -Root $PSScriptRoot -Install

Write-Host '[4/5] Installing and building the frontend' -ForegroundColor Cyan
Push-Location frontend
try {
    Invoke-Checked 'npm.cmd' @('ci', '--no-audit', '--no-fund')
    Invoke-Checked 'npm.cmd' @('run', 'build')
} finally { Pop-Location }

Write-Host '[5/5] Running regression and lint checks' -ForegroundColor Cyan
Invoke-Checked 'uv.exe' @('run', '--locked', 'pytest', '-q')
Invoke-Checked 'uv.exe' @('run', '--locked', 'ruff', 'check', 'backend')
Write-Host 'Setup complete. Run powershell -ExecutionPolicy Bypass -File .\start.ps1' -ForegroundColor Green
