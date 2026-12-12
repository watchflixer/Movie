#!/usr/bin/env bash
# DramaHub launcher: creates the database, seeds the demo catalogue once, then serves the app.
set -euo pipefail
cd "$(dirname "$0")"

PY=${PYTHON:-python3}

if ! "$PY" -c "import fastapi, uvicorn" >/dev/null 2>&1; then
  echo "Installing dependencies…"
  "$PY" -m pip install --quiet --break-system-packages -r requirements.txt
fi

if [ ! -f data/catalog.json ]; then
  echo "Seeding demo catalogue…"
  "$PY" seed.py
fi

PORT=${DRAMAHUB_PORT:-8787}
HOST=${DRAMAHUB_HOST:-127.0.0.1}
echo "DramaHub → http://${HOST}:${PORT}"
exec "$PY" server.py
