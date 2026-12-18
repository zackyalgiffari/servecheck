#!/usr/bin/env bash
# Run the API (uvicorn :8420) and the frontend (Vite :5180, proxying /api) together. Ctrl-C stops both.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Keep the virtualenv and node_modules on ext4, off the slow /mnt drive.
export UV_PROJECT_ENVIRONMENT="${UV_PROJECT_ENVIRONMENT:-$HOME/.venvs/serve-check}"
NODE_MODULES_DIR="${NODE_MODULES_DIR:-$HOME/.cache/serve-check/node_modules}"
export PATH="$HOME/.bun/bin:$PATH"

if [ ! -e "$ROOT/frontend/node_modules" ]; then
  mkdir -p "$NODE_MODULES_DIR"
  ln -s "$NODE_MODULES_DIR" "$ROOT/frontend/node_modules"
fi
(cd "$ROOT/backend" && uv sync --quiet)
(cd "$ROOT/frontend" && bun install --silent)

API_PORT="${API_PORT:-8420}"
(cd "$ROOT/backend" && exec uv run uvicorn servecheck.main:app --host 127.0.0.1 --port "$API_PORT" --reload --timeout-graceful-shutdown 2) &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

cd "$ROOT/frontend" && SERVECHECK_API="http://127.0.0.1:$API_PORT" bun run dev
