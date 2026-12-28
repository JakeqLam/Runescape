# Build standalone Windows GUI executable: dist\TutorialIsland.exe
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path $PSScriptRoot -Parent
Set-Location $repoRoot
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run setup.ps1 first (no .venv found).' }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe' }
if (-not (Test-Path $uv)) { throw 'uv not found - run setup.ps1 first.' }

& $python -c "import PyInstaller"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing PyInstaller into .venv (existing build tool only, not a runtime dependency)...'
    & $uv pip install --python $python pyinstaller
    if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller.' }
}

$buildDir = Join-Path $repoRoot 'build\tutorialisland'
Remove-Item -Recurse -Force $buildDir -ErrorAction SilentlyContinue
if (Test-Path (Join-Path $repoRoot 'dist\TutorialIsland.exe')) {
    Remove-Item -Force (Join-Path $repoRoot 'dist\TutorialIsland.exe')
}
& $python -m PyInstaller --noconfirm --distpath (Join-Path $repoRoot 'dist') --workpath $buildDir (Join-Path $repoRoot 'tutorialisland\tutorialisland.spec')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed (close TutorialIsland.exe if running, then retry).' }

$exe = Join-Path $repoRoot 'dist\TutorialIsland.exe'
if (-not (Test-Path $exe)) { throw "Expected exe not found: $exe" }
Write-Host ("Built: {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB)) -ForegroundColor Green

# Smoke-test the built executable headlessly and verify independent data persistence path.
$smokeOut = Join-Path $buildDir 'smoke-test.json'
$proc = Start-Process -FilePath $exe -ArgumentList @('--smoke-test', '--smoke-output', $smokeOut) -Wait -PassThru
if ($proc.ExitCode -ne 0) { throw "Built exe smoke-test failed with exit code $($proc.ExitCode)" }
if (-not (Test-Path $smokeOut)) { throw "Built exe did not write smoke result: $smokeOut" }
$smoke = Get-Content $smokeOut -Raw | ConvertFrom-Json
if (-not $smoke.ok) { throw 'Built exe smoke-test reported ok=false' }
Write-Host ("Smoke-test OK: {0} v{1}, data dir {2}" -f $smoke.app, $smoke.version, $smoke.data_dir) -ForegroundColor Green
exit 0
