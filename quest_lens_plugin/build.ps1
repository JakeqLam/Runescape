# Standalone Quest Lens; uses existing RuneLite runtime jars. No Target Lens or
# launcher settings modifications. Install only in a permitted test client.
param([switch]$Install)
$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
$repo = Join-Path $env:USERPROFILE ".runelite\repository2"
if (-not (Test-Path $repo)) { throw "Missing RuneLite runtime repository: $repo" }
$candidates = @()
if ($env:TARGET_LENS_JDK) { $candidates += (Join-Path $env:TARGET_LENS_JDK "bin\javac.exe") }
if ($env:JAVA_HOME) { $candidates += (Join-Path $env:JAVA_HOME "bin\javac.exe") }
if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA "TargetLensTools\jdk11\bin\javac.exe") }
$onPath = Get-Command javac.exe -ErrorAction SilentlyContinue
if ($onPath) { $candidates += $onPath.Source }
$javac = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $javac) { throw "JDK 11+ required" }
$jar = Join-Path (Split-Path -Parent $javac) "jar.exe"
$jars = @(Get-ChildItem $repo -Filter "*.jar" | Sort-Object Name)
if (-not ($jars | Where-Object Name -like "client-*.jar")) { throw "Missing client jar" }
if (-not ($jars | Where-Object Name -like "runelite-api-*-runtime.jar")) { throw "Missing runtime API jar" }
$classpath = ($jars | ForEach-Object FullName) -join ";"
$build = Join-Path $here "build"
New-Item -ItemType Directory -Path $build -Force | Out-Null
$staging = Join-Path $build ([Guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $staging | Out-Null
try {
    $sources = @(Get-ChildItem (Join-Path $here "src\main\java") -Filter "*.java" -Recurse | ForEach-Object FullName)
    & $javac --release 11 -encoding UTF-8 -cp $classpath -d $staging @sources
    if ($LASTEXITCODE -ne 0) { throw "Quest Lens compilation failed" }
    $out = Join-Path $build "quest-lens.jar"
    & $jar --create --file $out -C $staging .
    if ($LASTEXITCODE -ne 0) { throw "Quest Lens packaging failed" }
    Write-Output "Built $out"
    if ($Install) {
        $dir = Join-Path $env:USERPROFILE ".runelite\sideloaded-plugins"
        New-Item -ItemType Directory -Path $dir -Force | Out-Null
        Copy-Item $out (Join-Path $dir "quest-lens.jar") -Force
        Write-Output "Installed standalone Quest Lens. Restart the permitted developer-mode client, enable Quest Lens, leave Target Lens unchanged."
    }
} finally {
    Remove-Item -LiteralPath $staging -Recurse -Force
}
