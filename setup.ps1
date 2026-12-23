$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
function Invoke-Uv {
    & uv @args
    if ($LASTEXITCODE -ne 0) { throw "uv failed: $args" }
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    winget install --id astral-sh.uv --exact --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw 'uv installation failed.' }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')
}
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Restart PowerShell and rerun setup.ps1.' }
Invoke-Uv python install 3.12.16
if (-not (Test-Path uv.lock)) {
    Write-Host 'First-time maintainer setup: generating lockfile.'
    Invoke-Uv lock
}
Invoke-Uv sync --locked
Invoke-Uv run --locked python -c "import sys, cv2, numpy, pytest; assert sys.version_info[:3] == (3,12,16); print('Python:', sys.version.split()[0]); print('OpenCV:', cv2.__version__); print('NumPy:', numpy.__version__); print('pytest:', pytest.__version__)"
Invoke-Uv run --locked ruff --version
Write-Host 'Setup complete.' -ForegroundColor Green
