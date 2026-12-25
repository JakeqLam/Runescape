# Builds the Target Lens RuneLite sideload plugin.
#
# Requirements:
#   - RuneLite has been run at least once (its jars live in %USERPROFILE%\.runelite\repository2)
#   - A JDK 11+ (javac) is available.  build.ps1 looks at:
#       1. $env:TARGET_LENS_JDK
#       2. $env:JAVA_HOME
#       3. %LOCALAPPDATA%\TargetLensTools\jdk11
#       4. javac on PATH
#
# Output: build\target-lens.jar
# With -Install it is also copied to %USERPROFILE%\.runelite\sideloaded-plugins\
param(
    [switch]$Install
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo2 = Join-Path $env:USERPROFILE ".runelite\repository2"
if (-not (Test-Path $repo2)) {
    throw "RuneLite repository not found at $repo2 - run RuneLite once first."
}

function Find-Javac {
    $candidates = @()
    if ($env:TARGET_LENS_JDK) { $candidates += (Join-Path $env:TARGET_LENS_JDK "bin\javac.exe") }
    if ($env:JAVA_HOME) { $candidates += (Join-Path $env:JAVA_HOME "bin\javac.exe") }
    $local = Join-Path $env:LOCALAPPDATA "TargetLensTools\jdk11\bin\javac.exe"
    $candidates += $local
    foreach ($c in $candidates) {
        if (Test-Path $c) { return $c }
    }
    $onPath = Get-Command javac.exe -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    throw "javac not found. Set TARGET_LENS_JDK to a JDK 11+ home, or install one under $env:LOCALAPPDATA\TargetLensTools\jdk11."
}

$javac = Find-Javac
$jarTool = Join-Path (Split-Path -Parent (Split-Path -Parent $javac)) "bin\jar.exe"
$toolDir = Split-Path -Parent $javac
$jarTool = Join-Path $toolDir "jar.exe"
if (-not (Test-Path $jarTool)) { throw "jar.exe not found next to javac at $jarTool" }

$jars = Get-ChildItem -Path $repo2 -Filter "*.jar" | Sort-Object Name
if (-not ($jars | Where-Object { $_.Name -like "client-*.jar" })) {
    throw "No RuneLite client jar in $repo2"
}
if (-not ($jars | Where-Object { $_.Name -like "runelite-api-*-runtime.jar" })) {
    throw "No runelite-api runtime jar in $repo2"
}
$classpath = ($jars | ForEach-Object { $_.FullName }) -join ";"

$srcRoot = Join-Path $here "src\main\java"
$buildDir = Join-Path $here "build"
$classesDir = Join-Path $buildDir "classes"
if (Test-Path $classesDir) { Remove-Item -Recurse -Force $classesDir }
New-Item -ItemType Directory -Force -Path $classesDir | Out-Null

$sources = @(Get-ChildItem -Path $srcRoot -Recurse -Filter "*.java" | ForEach-Object { $_.FullName })
Write-Output "Compiling $($sources.Count) source file(s) with $javac"
$previousErrorAction = $ErrorActionPreference
$ErrorActionPreference = "Continue"
& $javac --release 11 -encoding UTF-8 -nowarn -cp $classpath -d $classesDir @sources | ForEach-Object { Write-Output "$_" }
$javacExit = $LASTEXITCODE
$ErrorActionPreference = $previousErrorAction
if ($javacExit -ne 0) { throw "javac failed with exit code $javacExit" }

$outJar = Join-Path $buildDir "target-lens.jar"
if (Test-Path $outJar) { Remove-Item -Force $outJar }
& $jarTool --create --file $outJar -C $classesDir .
if ($LASTEXITCODE -ne 0) { throw "jar failed with exit code $LASTEXITCODE" }
Write-Output "Built $outJar ($([Math]::Round((Get-Item $outJar).Length / 1KB, 1)) KB)"

# Build the tiny java agent used when RuneLite is started through its normal
# launcher / the Jagex Launcher (see runelite_plugin/README.md).
$agentSrcRoot = Join-Path $here "src\agent\java"
$agentClasses = Join-Path $buildDir "agent-classes"
if (Test-Path $agentClasses) { Remove-Item -Recurse -Force $agentClasses }
New-Item -ItemType Directory -Force -Path $agentClasses | Out-Null
$agentSources = @(Get-ChildItem -Path $agentSrcRoot -Recurse -Filter "*.java" | ForEach-Object { $_.FullName })
& $javac --release 11 -encoding UTF-8 -nowarn -d $agentClasses @agentSources
if ($LASTEXITCODE -ne 0) { throw "javac (agent) failed with exit code $LASTEXITCODE" }
$agentJar = Join-Path $buildDir "target-lens-agent.jar"
if (Test-Path $agentJar) { Remove-Item -Force $agentJar }
$agentManifest = Join-Path $buildDir "agent-manifest.mf"
Set-Content -Path $agentManifest -Encoding ASCII -Value @(
    "Manifest-Version: 1.0",
    "Premain-Class: targetlens.LauncherAgent",
    ""
)
& $jarTool --create --file $agentJar --manifest $agentManifest -C $agentClasses .
if ($LASTEXITCODE -ne 0) { throw "jar (agent) failed with exit code $LASTEXITCODE" }
Write-Output "Built $agentJar ($([Math]::Round((Get-Item $agentJar).Length / 1KB, 1)) KB)"

# Bundle the jars with the Python package so the control panel can sideload
# them automatically when it opens (and PyInstaller includes them via assets/).
$assetsDir = Join-Path (Split-Path -Parent $here) "opencvbot\assets"
if (Test-Path $assetsDir) {
    Copy-Item -Force $outJar (Join-Path $assetsDir "target-lens.jar")
    Copy-Item -Force $agentJar (Join-Path $assetsDir "target-lens-agent.jar")
    Write-Output "Bundled $(Join-Path $assetsDir 'target-lens.jar') and target-lens-agent.jar"
}

if ($Install) {
    $sideDir = Join-Path $env:USERPROFILE ".runelite\sideloaded-plugins"
    New-Item -ItemType Directory -Force -Path $sideDir | Out-Null
    $dest = Join-Path $sideDir "target-lens.jar"
    Copy-Item -Force $outJar $dest
    $libDir = Join-Path $env:USERPROFILE ".runelite\target-lens-libs"
    New-Item -ItemType Directory -Force -Path $libDir | Out-Null
    Copy-Item -Force $agentJar (Join-Path $libDir "target-lens-agent.jar")
    Write-Output "Installed $dest and $(Join-Path $libDir 'target-lens-agent.jar')"
}
