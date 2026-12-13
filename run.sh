#!/usr/bin/env bash
# Start Devana. ./run.sh        -> only this computer (http://localhost:8000)
#               ./run.sh --lan  -> friends on the same Wi-Fi can open http://<your-ip>:8000
set -e
cd "$(dirname "$0")"
[ -d .venv ] || { python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt; }
[ -f .env ] || { cp .env.example .env; echo "Created .env: add your OPENAI_API_KEY (or leave empty for mock mode)"; }
HOST=127.0.0.1
if [ "$1" = "--lan" ]; then HOST=0.0.0.0; echo "LAN mode: share http://$(hostname -I | awk '{print $1}'):8000"; fi
exec .venv/bin/uvicorn devana.main:app --host "$HOST" --port 8000
