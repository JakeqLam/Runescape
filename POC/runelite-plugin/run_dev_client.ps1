param(
    [string]$RuneLiteHome = (Join-Path $env:USERPROFILE ".runelite"),
    [int]$Port = 8765,
    [string]$JavaExe = (Join-Path $env:LOCALAPPDATA "RuneLite\jre\bin\java.exe"),
    [switch]$DisableGpu,
    [string]$JagexAuthJar = "",
    [switch]$NoJagexAuth
)

$ErrorActionPreference = "Stop"
$pluginRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = Split-Path -Parent $pluginRoot
$repository = Join-Path $RuneLiteHome "repository2"
if (-not (Test-Path $repository)) {
    throw "RuneLite repository2 not found at $repository"
}
if (-not (Test-Path $JavaExe)) {
    throw "Bundled RuneLite JRE not found at $JavaExe"
}

# The cached official launcher jars include JagexAuthPlugin/JagexAuthPanel, but not the
# separate runtimeOnly artifact net.runelite:jagexauth that contains the JagexAuth-*.exe
# helper. Without it, "Add Jagex Account" fails with "jagexauth not found". This is the
# same official artifact the RuneLite Gradle/IDE developer workflow adds at runtime.
$jagexAuthVersion = "0.3"
$jagexAuthSha256 = "36048b7c23726906bd2cba4318ab56a4d9d330a7392ce5fd63910379d941ad18"
$jagexAuthUrl = "https://repo.runelite.net/net/runelite/jagexauth/$jagexAuthVersion/jagexauth-$jagexAuthVersion.jar"
$depsDir = Join-Path $repoRoot "outputs\runelite-dev-deps"
$jagexAuthCache = Join-Path $depsDir "jagexauth-$jagexAuthVersion.jar"
$jagexAuthPath = $null

if (-not $NoJagexAuth) {
    if ($JagexAuthJar) {
        if (-not (Test-Path $JagexAuthJar)) {
            throw "JagexAuth jar not found: $JagexAuthJar"
        }
        $jagexAuthPath = (Resolve-Path $JagexAuthJar).Path
    } else {
        if (-not (Test-Path $jagexAuthCache)) {
            New-Item -ItemType Directory -Force $depsDir | Out-Null
            Write-Host "Downloading official RuneLite JagexAuth runtime artifact $jagexAuthVersion..."
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
            Invoke-WebRequest -Uri $jagexAuthUrl -OutFile $jagexAuthCache -UseBasicParsing
        }
        $actualHash = (Get-FileHash -Algorithm SHA256 -Path $jagexAuthCache).Hash.ToLowerInvariant()
        if ($actualHash -ne $jagexAuthSha256) {
            throw "JagexAuth jar SHA-256 mismatch at $jagexAuthCache (expected $jagexAuthSha256, got $actualHash). Delete the cached file or pass -JagexAuthJar."
        }
        $jagexAuthPath = $jagexAuthCache
    }
}

# Direct client launch intentionally omits -Drunelite.launcher.version.
# RuneLite disables developer mode when that launcher property is present.
$jars = @(Get-ChildItem -Path $repository -Filter "*.jar" | ForEach-Object { $_.FullName })
if ($jagexAuthPath) {
    $jars += $jagexAuthPath
}
$classpath = $jars -join ";"
$outDir = Join-Path $repoRoot "outputs"
New-Item -ItemType Directory -Force $outDir | Out-Null
$stdout = Join-Path $outDir "runelite-dev-client.out.log"
$stderr = Join-Path $outDir "runelite-dev-client.err.log"

$javaArgs = @(
    "-ea",
    "-Xmx768m",
    "-Xss2m",
    "-Dsun.java2d.d3d=true",
    "-Dsun.java2d.opengl=false",
    "-Dvisionstudio.bridge.port=$Port"
)
if ($DisableGpu) {
    $javaArgs += "-Dsun.java2d.opengl=false"
}
$javaArgs += @(
    "-cp", ('"' + $classpath + '"'),
    "net.runelite.client.RuneLite",
    "--developer-mode"
)

$process = Start-Process -FilePath $JavaExe -ArgumentList $javaArgs `
    -WorkingDirectory $RuneLiteHome -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
Write-Host "Started RuneLite dev client PID $($process.Id) on bridge port $Port"
if ($jagexAuthPath) {
    Write-Host "Jagex Auth runtime artifact: $jagexAuthPath"
} else {
    Write-Host "Jagex Auth runtime artifact: skipped (-NoJagexAuth); Add Jagex Account will not work"
}
Write-Host "stdout: $stdout"
Write-Host "stderr: $stderr"
