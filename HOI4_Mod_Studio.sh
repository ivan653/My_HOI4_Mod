#!/usr/bin/env bash
set -e
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"

if command -v git >/dev/null 2>&1 && [ -d ".git" ]; then
  if git remote get-url origin >/dev/null 2>&1; then
    echo "[Git] Оновлення з репозиторію..."
    git pull --rebase --autostash || true
  fi
fi

cd "$ROOT_DIR/editor"
[ -d "node_modules" ] || npm install
[ -d "dist" ] || npm run build

(sleep 1.5 && xdg-open "http://localhost:3001" >/dev/null 2>&1) &
exec node server/index.js
