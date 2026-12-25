# Launches RuneLite in developer mode so locally sideloaded plugins
# (%USERPROFILE%\.runelite\sideloaded-plugins\*.jar) are loaded.
#
# RuneLite's normal launcher always passes a launcher version, which disables
# developer mode inside the client, so this script starts the same client jar
# directly with the bundled JRE.  It uses the same jars from
# %USERPROFILE%\.runelite\repository2 that the launcher keeps updated.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File runelite_plugin\run_dev.ps1
#   powershell -ExecutionPolicy Bypass -File runelite_plugin\run_dev.ps1 --debug
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ClientArgs
)

$ErrorActionPreference = "Stop"
$repo2 = Join-Path $env:USERPROFILE ".runelite\repository2"
if (-not (Test-Path $repo2)) {
    throw "RuneLite repository not found at $repo2 - run RuneLite once first."
}
$java = Join-Path $env:LOCALAPPDATA "RuneLite\jre\bin\javaw.exe"
if (-not (Test-Path $java)) {
    $java = Join-Path $env:LOCALAPPDATA "RuneLite\jre\bin\java.exe"
}
if (-not (Test-Path $java)) {
    throw "RuneLite JRE not found under $env:LOCALAPPDATA\RuneLite\jre - run the normal RuneLite launcher once first."
}

$jars = @(Get-ChildItem -Path $repo2 -Filter "*.jar" | Sort-Object Name)
$clientJar = $jars | Where-Object { $_.Name -like "client-*.jar" } | Select-Object -Last 1
if (-not $clientJar) { throw "No RuneLite client jar in $repo2" }
# Developer-mode plugins such as DevTools need the full API jar (gameval
# classes); the launcher's stripped *-runtime.jar omits them.  Fetch the
# matching full API jar once if it is not already present.
$clientVersion = ($clientJar.BaseName -replace '^client-', '')
$libDir = Join-Path $env:USERPROFILE ".runelite\target-lens-libs"
$fullApiJar = Join-Path $libDir "runelite-api-$clientVersion.jar"
if ($clientVersion -and -not (Test-Path $fullApiJar)) {
    New-Item -ItemType Directory -Force -Path $libDir | Out-Null
    $url = "https://repo.runelite.net/net/runelite/runelite-api/$clientVersion/runelite-api-$clientVersion.jar"
    try {
        curl.exe -sL --fail --retry 1 -o $fullApiJar $url 2>$null
    } catch {
        Write-Warning "Could not download full runelite-api jar from $url (DevTools may fail to start; the sideloaded plugin still works)."
    }
}
if ($clientVersion -and (Test-Path $fullApiJar)) {
    $jars = @(Get-Item $fullApiJar) + @($jars)
}
# The Jagex login helper used by the hidden "Jagex Accounts" dev panel lives
# in the separate net.runelite:jagexauth:0.3 artifact (not in the client jar).
$jagexAuthJar = Join-Path $libDir "jagexauth-0.3.jar"
if ($clientVersion -and -not (Test-Path $jagexAuthJar)) {
    New-Item -ItemType Directory -Force -Path $libDir | Out-Null
    $authUrl = "https://repo.runelite.net/net/runelite/jagexauth/0.3/jagexauth-0.3.jar"
    try {
        curl.exe -sL --fail --retry 1 -o $jagexAuthJar $authUrl 2>$null
    } catch {
        Write-Warning "Could not download the Jagex auth helper from $authUrl (Add Jagex Account will fail)."
    }
}
if ($clientVersion -and (Test-Path $jagexAuthJar)) {
    $jars = @(Get-Item $jagexAuthJar) + @($jars)
}
$classpath = ($jars | ForEach-Object { $_.FullName }) -join ";"

$sideDir = Join-Path $env:USERPROFILE ".runelite\sideloaded-plugins"
if (-not (Test-Path (Join-Path $sideDir "target-lens.jar"))) {
    Write-Warning "target-lens.jar is not installed in $sideDir - run runelite_plugin\build.ps1 -Install first."
}

$clientArgList = [System.Collections.Generic.List[string]]::new()
$clientArgList.Add("--developer-mode")
if ($ClientArgs) {
    foreach ($arg in $ClientArgs) {
        if ($arg) { $clientArgList.Add([string]$arg) }
    }
}
if (-not $clientArgList.Contains("--noupdate")) {
    # --noupdate is accepted by the client; harmless and avoids updater popups in dev mode
    $clientArgList.Add("--noupdate")
}

$argList = [System.Collections.Generic.List[string]]::new()
foreach ($arg in @(
    "-ea",
    "-Xmx768m",
    "-Xss2m",
    "-XX:CompileThreshold=1500",
    "-Dsun.java2d.d3d=true",
    "-Dsun.java2d.opengl=false",
    "-Drunelite.launcher.blacklistedDlls=RTSSHooks.dll,RTSSHooks64.dll,NahimicOSD.dll,NahimicMSIOSD.dll,Nahimic2OSD.dll,Nahimic2DevProps.dll,k_fps32.dll,k_fps64.dll,SS2DevProps.dll,SS2OSD.dll,GTIII-OSD64-GL.dll,GTIII-OSD64-VK.dll,GTIII-OSD64.dll,OWExplorer.dll,OWClient.dll,OWUtils.dll",
    "-cp",
    $classpath,
    "net.runelite.client.RuneLite"
)) {
    $argList.Add($arg)
}
foreach ($arg in $clientArgList) { $argList.Add($arg) }

Write-Output "Starting RuneLite dev client with $($clientJar.Name) ($($jars.Count) jars)"
$proc = Start-Process -FilePath $java -ArgumentList $argList.ToArray() -WorkingDirectory (Join-Path $env:USERPROFILE ".runelite") -PassThru
Write-Output "PID $($proc.Id). Logs: $env:USERPROFILE\.runelite\logs\client.log"
