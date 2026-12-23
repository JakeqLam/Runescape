# Shared PowerShell helpers. Does not modify the user's PowerShell profile.
$ErrorActionPreference = 'Stop'

function Invoke-Checked {
    param([string]$Executable, [string[]]$Arguments)
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Executable failed (exit $LASTEXITCODE): $($Arguments -join ' ')"
    }
}

function Find-Tool {
    param([string]$Name)
    Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
}

function Refresh-ToolPath {
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine') +
                 ';' + [Environment]::GetEnvironmentVariable('Path', 'User') +
                 ';' + (Join-Path $env:LOCALAPPDATA 'Microsoft\WinGet\Links')
}

function Ensure-Tool {
    param([string]$Name, [string]$PackageId)
    if (-not (Find-Tool $Name)) {
        if (-not (Find-Tool 'winget.exe')) {
            throw "Install $Name manually or install Windows Package Manager (winget), then rerun setup.ps1."
        }
        Invoke-Checked 'winget.exe' @('install', '--id', $PackageId, '--exact', '--accept-package-agreements', '--accept-source-agreements')
        Refresh-ToolPath
    }
    if (-not (Find-Tool $Name)) {
        throw "$Name not found. Open a new PowerShell terminal and rerun setup.ps1."
    }
}

function Initialize-ProjectNode {
    param([string]$Root, [switch]$Install)
    if (-not (Find-Tool 'fnm.exe')) {
        throw 'fnm is not available. Run setup.ps1 first.'
    }
    $nodeVersion = (Get-Content (Join-Path $Root '.node-version') -Raw).Trim().TrimStart('v')
    $environment = & fnm.exe env --shell powershell | Out-String
    if ($LASTEXITCODE -ne 0) { throw 'fnm environment initialization failed.' }
    Invoke-Expression $environment
    if ($Install) { Invoke-Checked 'fnm.exe' @('install', $nodeVersion) }
    Invoke-Checked 'fnm.exe' @('use', $nodeVersion)
    $actual = (& node.exe --version | Out-String).Trim().TrimStart('v')
    if ($LASTEXITCODE -ne 0 -or $actual -ne $nodeVersion) {
        throw "Node version mismatch. Expected $nodeVersion, found $actual."
    }
}
