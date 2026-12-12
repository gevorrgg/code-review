#!/usr/bin/env bash
# Start the FastAPI application. All server settings live in .env
# Usage:
#   ./run.sh          — start the server (host, port, reload, workers… are read from .env)
#   ./run.sh test     — run tests (extra arguments are passed to pytest)
# Any setting can be overridden for one run: PORT=9000 ./run.sh
set -euo pipefail

cd "$(dirname "$0")"

MODE="${1:-run}"

# Virtual environment
if [ ! -d .venv ]; then
  echo ">> Creating virtual environment .venv"
  python3 -m venv .venv
fi
source .venv/bin/activate

# Dependencies: reinstall only when requirements files have changed
STAMP=".venv/.installed"
if [ ! -f "$STAMP" ] || [ requirements.txt -nt "$STAMP" ] || [ requirements-dev.txt -nt "$STAMP" ]; then
  echo ">> Installing dependencies"
  pip install -q --upgrade pip
  pip install -q -r requirements-dev.txt
  touch "$STAMP"
fi

# .env
if [ ! -f .env ] && [ -f .env.example ]; then
  echo ">> .env not found, copying from .env.example"
  cp .env.example .env
fi

case "$MODE" in
  run)
    exec python -m app
    ;;
  test)
    shift || true
    exec pytest "$@"
    ;;
  *)
    echo "Unknown mode: $MODE (use: ./run.sh or ./run.sh test)" >&2
    exit 1
    ;;
esac
