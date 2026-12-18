<#
.SYNOPSIS
Run the API (uvicorn on 127.0.0.1:8420, auto-reload) and the frontend (Vite on 127.0.0.1:5180) for development.

.DESCRIPTION
Windows equivalent of dev.sh. Ctrl+C stops both. Open http://127.0.0.1:5180.
#>
param([int]$ApiPort = 8420)
$ErrorActionPreference = 'Stop'
$Root = $PSScriptRoot

Push-Location (Join-Path $Root 'backend')
try { & uv sync --all-extras; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } } finally { Pop-Location }
Push-Location (Join-Path $Root 'frontend')
try { & bun install; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE } } finally { Pop-Location }

$api = Start-Process -FilePath 'uv' -PassThru -NoNewWindow -WorkingDirectory (Join-Path $Root 'backend') -ArgumentList @(
    'run', 'uvicorn', 'servecheck.main:app', '--host', '127.0.0.1', '--port', "$ApiPort",
    '--reload', '--timeout-graceful-shutdown', '2'
)
try {
    $env:SERVECHECK_API = "http://127.0.0.1:$ApiPort"
    Push-Location (Join-Path $Root 'frontend')
    & bun run dev
}
finally {
    Pop-Location
    # The reloader starts child processes; end the whole tree.
    if (-not $api.HasExited) { & taskkill /PID $api.Id /T /F | Out-Null }
}
