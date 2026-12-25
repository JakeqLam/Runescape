# Build the one-file Windows GUI executable: dist\OSRS OpenCV Bot.exe
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)   # repository root
$python = Join-Path (Get-Location) '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) { throw 'Run setup.ps1 first (no .venv found).' }

$uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
if (-not $uv) { $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe' }
if (-not (Test-Path $uv)) { throw 'uv not found - run setup.ps1 first.' }

& $python -c "import PyInstaller"
if ($LASTEXITCODE -ne 0) {
    Write-Host 'Installing PyInstaller into .venv (build tool only, not a runtime dependency)...'
    & $uv pip install --python $python pyinstaller
    if ($LASTEXITCODE -ne 0) { throw 'Could not install PyInstaller.' }
}

# Keep the sideloaded RuneLite plugin jar in sync with the exe (the control
# panel copies the bundled assets/target-lens.jar on startup).
$pluginBuild = Join-Path (Get-Location) 'runelite_plugin\build.ps1'
if (Test-Path $pluginBuild) {
    try {
        & powershell -NoProfile -ExecutionPolicy Bypass -File $pluginBuild -Install | ForEach-Object { Write-Host $_ }
        if ($LASTEXITCODE -ne 0) { Write-Warning 'Target Lens plugin build returned a non-zero exit code; using existing assets/target-lens.jar.' }
    } catch {
        Write-Warning "Could not rebuild Target Lens plugin ($($_.Exception.Message)); using existing assets/target-lens.jar."
    }
}

# Preserve any legacy exe-adjacent user data (settings, macros, PlayerSense)
# before wiping dist; new exe builds read/write %LOCALAPPDATA%\OSRS OpenCV Bot\opencvbot_data.
$legacyData = Join-Path (Get-Location) 'dist\opencvbot_data'
if (Test-Path $legacyData) {
    $localRoot = if ($env:LOCALAPPDATA) { $env:LOCALAPPDATA } else { Join-Path $env:USERPROFILE 'AppData\Local' }
    $stableData = Join-Path $localRoot 'OSRS OpenCV Bot\opencvbot_data'
    New-Item -ItemType Directory -Force -Path $stableData | Out-Null
    Get-ChildItem -Path $legacyData -File -ErrorAction SilentlyContinue | ForEach-Object {
        $dest = Join-Path $stableData $_.Name
        if (-not (Test-Path $dest) -or $_.LastWriteTimeUtc -gt (Get-Item $dest).LastWriteTimeUtc) {
            Copy-Item -Force $_.FullName $dest
        }
    }
}

# Close the running exe first if you rebuild over it.
Remove-Item -Recurse -Force build -ErrorAction SilentlyContinue
Remove-Item -Recurse -Force dist -ErrorAction SilentlyContinue
& $python -m PyInstaller --noconfirm opencvbot\opencvbot_gui.spec
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed (close OSRS OpenCV Bot.exe if it is running, then retry).' }

$exe = Join-Path (Get-Location) 'dist\OSRS OpenCV Bot.exe'
if (-not (Test-Path $exe)) { throw "Expected exe not found: $exe" }
Write-Host ("Built: {0} ({1:N1} MB)" -f $exe, ((Get-Item $exe).Length / 1MB)) -ForegroundColor Green
exit 0
