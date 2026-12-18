<#
.SYNOPSIS
Run ServeCheck on this machine.

.DESCRIPTION
The first run installs what it needs and builds the web UI; later runs start in a few seconds. Then it opens
http://127.0.0.1:8000 in your browser. Ctrl+C stops it.

If PowerShell refuses to run scripts, start it with:
  powershell -ExecutionPolicy Bypass -File .\run.ps1

.EXAMPLE
.\run.ps1
.\run.ps1 -Port 8080 -Rebuild -NoBrowser
#>
param(
    [int]$Port = 8000,
    [switch]$Rebuild,
    [switch]$NoBrowser
)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

function Assert-Command([string]$Name, [string]$Url) {
    if (-not (Get-Command $Name -ErrorAction SilentlyContinue)) {
        Write-Host "ServeCheck needs ${Name}. Install it from $Url and run this again." -ForegroundColor Red
        exit 1
    }
}

function Invoke-Checked([string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Assert-Command 'git' 'https://git-scm.com/downloads'
Assert-Command 'uv' 'https://docs.astral.sh/uv/getting-started/installation/'
Assert-Command 'bun' 'https://bun.sh/docs/installation'

if ($Rebuild -or -not (Test-Path (Join-Path $Root 'frontend\dist\index.html'))) {
    Write-Host 'Building the web UI...'
    Push-Location (Join-Path $Root 'frontend')
    try {
        Invoke-Checked 'bun' @('install', '--frozen-lockfile')
        Invoke-Checked 'bun' @('run', 'build')
    }
    finally { Pop-Location }
}

Push-Location (Join-Path $Root 'backend')
try {
    # --inexact keeps a contributor's dev tools installed in the same environment.
    Invoke-Checked 'uv' @('sync', '--locked', '--no-dev', '--inexact')
    $serveArgs = @('run', '--no-sync', 'servecheck', 'serve', '--port', "$Port")
    if (-not $NoBrowser) { $serveArgs += '--open' }
    Invoke-Checked 'uv' $serveArgs
}
finally { Pop-Location }
