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

# Rebuild dist if missing or if any source file is newer than dist/index.html
if [ ! -f "dist/index.html" ] || [ -n "$(find src index.html package.json -newer dist/index.html 2>/dev/null | head -n 1)" ]; then
  echo "[Build] Оновлення UI збірки..."
  npm run build
fi

(sleep 1.5 && xdg-open "http://localhost:3001" >/dev/null 2>&1) &
exec node server/index.js
