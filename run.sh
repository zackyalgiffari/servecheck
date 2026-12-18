#!/usr/bin/env bash
# Run ServeCheck on this machine. The first run installs what it needs and builds the web UI; later runs start in
# a few seconds. Then it opens http://127.0.0.1:8000 in your browser. Ctrl+C stops it.
#
#   ./run.sh [--port 8000] [--rebuild] [--no-browser]
#
# Windows (PowerShell): .\run.ps1
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PORT="${PORT:-8000}"
REBUILD=0
OPEN=--open

while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="$2"; shift ;;
    --rebuild) REBUILD=1 ;;
    --no-browser) OPEN= ;;
    -h|--help) sed -n '2,7p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $1 (see ./run.sh --help)" >&2; exit 2 ;;
  esac
  shift
done

need() {
  command -v "$1" >/dev/null 2>&1 || { echo "ServeCheck needs $1. Install it from $2 and run this again." >&2; exit 1; }
}
need git "https://git-scm.com/downloads"
need uv "https://docs.astral.sh/uv/getting-started/installation/"
need bun "https://bun.sh/docs/installation"
# The XGBoost wheel that ServeRoofline pins does not ship the OpenMP runtime on macOS; it looks for Homebrew's.
if [ "$(uname -s)" = Darwin ] && [ ! -e /opt/homebrew/opt/libomp/lib/libomp.dylib ] \
  && [ ! -e /usr/local/opt/libomp/lib/libomp.dylib ]; then
  echo "On macOS, ServeCheck needs the OpenMP runtime. Install it with Homebrew (https://brew.sh):" >&2
  echo "  brew install libomp" >&2
  exit 1
fi

if [ "$REBUILD" = 1 ] || [ ! -f "$ROOT/frontend/dist/index.html" ]; then
  echo "Building the web UI..."
  (cd "$ROOT/frontend" && bun install --frozen-lockfile && bun run build)
fi

cd "$ROOT/backend"
# --inexact keeps a contributor's dev tools installed in the same environment.
uv sync --locked --no-dev --inexact
exec uv run --no-sync servecheck serve --port "$PORT" $OPEN
