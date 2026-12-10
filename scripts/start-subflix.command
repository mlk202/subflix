#!/bin/bash
# Starts the SUBFLIX API and opens the console (macOS / Linux).
cd "$(dirname "$0")/.." || exit 1

if [ ! -x .venv/bin/python ]; then
  echo "[SUBFLIX] The virtual environment was not found in $(pwd)/.venv"
  echo "[SUBFLIX] Follow the setup steps in README.md first."
  read -r -n 1 -p "Press any key to close."
  exit 1
fi

open_console() {
  if command -v open >/dev/null; then open "http://localhost:8000/app/"; else xdg-open "http://localhost:8000/app/"; fi
}

# If SUBFLIX is already running, just open the console.
if curl -sf -m 2 http://127.0.0.1:8000/health >/dev/null; then
  open_console
  exit 0
fi

# Load local settings such as NTFY_TOPIC from .env
if [ -f .env ]; then
  set -a
  . ./.env
  set +a
fi

echo "[SUBFLIX] Getting the latest version..."
git pull --ff-only || echo "[SUBFLIX] Could not update, starting the current version."

(
  for _ in $(seq 1 30); do
    if curl -sf -m 1 http://127.0.0.1:8000/health >/dev/null; then open_console; break; fi
    sleep 1
  done
) &

echo "[SUBFLIX] Starting. The console opens in your browser."
echo "[SUBFLIX] Keep this window open while you use SUBFLIX. Press Ctrl+C or close it to stop."
.venv/bin/python -m uvicorn app.main:app
