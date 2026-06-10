#!/usr/bin/env bash
# Build frontend, sync artifacts to the VDS, install deps, migrate, restart.
# Run from repo root (Git Bash / WSL): bash scripts/deploy.sh
set -euo pipefail

HOST="root@93.115.14.193"
KEY="$HOME/.ssh/atamura_okk"
SSH="ssh -i $KEY -o StrictHostKeyChecking=accept-new"
DEST=/srv/atamura-sms
ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "== build frontend"
(cd "$ROOT/frontend" && npm ci --silent && npm run build)

echo "== sync artifacts"
rsync -az --delete -e "$SSH" "$ROOT/frontend/dist/" "$HOST:$DEST/web/"
rsync -az --delete -e "$SSH" \
  --exclude '.venv' --exclude '.env' --exclude '__pycache__' \
  --exclude '.pytest_cache' --exclude '.mypy_cache' --exclude '.ruff_cache' \
  "$ROOT/backend/" "$HOST:$DEST/api/"

echo "== install deps, migrate, restart"
$SSH "$HOST" "cd $DEST/api \
  && .venv/bin/pip install -q -e . \
  && .venv/bin/alembic upgrade head \
  && systemctl restart atamura-sms \
  && sleep 2 && curl -fsS http://127.0.0.1:8001/api/healthz"

echo
echo "== OK"
