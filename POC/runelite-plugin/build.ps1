param(
    [string]$JdkHome = $env:JAVA_HOME,
    [string]$RuneLiteHome = (Join-Path $env:USERPROFILE ".runelite"),
    [switch]$Install
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent $root

function Find-Javac([string]$preferred) {
    $candidates = @()
    if ($preferred) {
        $candidates += (Join-Path $preferred "bin\javac.exe")
    }
    $candidates += @(
        (Join-Path $env:LOCALAPPDATA "Temp\opencode\jdk11\jdk-11.0.33.1+1\bin\javac.exe"),
        (Join-Path $env:USERPROFILE ".jdks\*\bin\javac.exe")
    )
    foreach ($candidate in $candidates) {
        $resolved = Get-ChildItem -Path $candidate -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($resolved) { return $resolved.FullName }
    }
    $command = Get-Command javac.exe -ErrorAction SilentlyContinue
    if ($command) { return $command.Source }
    throw "javac.exe not found. Pass -JdkHome pointing at a JDK 11+ installation."
}

$javac = Find-Javac $JdkHome
$jdkBin = Split-Path -Parent $javac
$jar = Join-Path $jdkBin "jar.exe"
if (-not (Test-Path $jar)) {
    throw "jar.exe not found next to $javac"
}

$repository = Join-Path $RuneLiteHome "repository2"
$classpath = @(
    (Join-Path $repository "runelite-api-1.13.10-runtime.jar"),
    (Join-Path $repository "client-1.13.10.jar"),
    (Join-Path $repository "gson-2.8.5.jar"),
    (Join-Path $repository "guice-4.1.0-no_aop.jar"),
    (Join-Path $repository "aopalliance-1.0.jar"),
    (Join-Path $repository "javax.inject-1.jar"),
    (Join-Path $repository "slf4j-api-1.7.25.jar")
)
foreach ($entry in $classpath) {
    if (-not (Test-Path $entry)) {
        throw "Missing RuneLite dependency: $entry (is RuneLite 1.13.10 installed?)"
    }
}

$build = Join-Path $root "build"
$classes = Join-Path $build "classes"
$outJar = Join-Path $repo "outputs\vision-studio-bridge.jar"
New-Item -ItemType Directory -Force $classes | Out-Null
New-Item -ItemType Directory -Force (Split-Path -Parent $outJar) | Out-Null
Remove-Item -Recurse -Force $classes
New-Item -ItemType Directory -Force $classes | Out-Null

function To-ArgPath([string]$path) { return $path.Replace("\", "/") }

$sources = Get-ChildItem -Path (Join-Path $root "src\main\java") -Recurse -Filter "*.java" |
    ForEach-Object { $_.FullName }
$argFile = Join-Path $build "javac.args"
$argClasspath = ($classpath | ForEach-Object { To-ArgPath $_ }) -join ";"
$argLines = @(
    "-encoding", "UTF-8",
    "-source", "11",
    "-target", "11",
    "-classpath", ('"' + $argClasspath + '"'),
    "-d", ('"' + (To-ArgPath $classes) + '"')
)
$argLines += $sources | ForEach-Object { '"' + (To-ArgPath $_) + '"' }
Set-Content -Path $argFile -Value $argLines -Encoding ASCII
& $javac "@$argFile"
if ($LASTEXITCODE -ne 0) { throw "javac failed with exit code $LASTEXITCODE" }
& $jar --create --file $outJar -C $classes .
if ($LASTEXITCODE -ne 0) { throw "jar failed with exit code $LASTEXITCODE" }
Write-Host "Built $outJar"

if ($Install) {
    $sideload = Join-Path $RuneLiteHome "sideloaded-plugins"
    New-Item -ItemType Directory -Force $sideload | Out-Null
    $installed = Join-Path $sideload "vision-studio-bridge.jar"
    Copy-Item -Force $outJar $installed
    Write-Host "Installed $installed"
}
