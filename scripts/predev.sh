#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY=""
if command -v python3.11 >/dev/null 2>&1; then
  PY=python3.11
elif command -v python3 >/dev/null 2>&1; then
  PY=python3
else
  echo "需要已安装的 python3.11（推荐）或 python3。" >&2
  exit 1
fi

echo "==> predev: Python venv + pip（server/）"
cd "$ROOT/server"
if [[ ! -x .venv/bin/python ]]; then
  rm -rf .venv
  "$PY" -m venv .venv
fi
.venv/bin/python -m pip install -U pip
.venv/bin/python -m pip install -r requirements.txt

echo "==> predev: pnpm install（仓库根目录）"
cd "$ROOT"
command -v pnpm >/dev/null 2>&1 || {
  echo "需要 pnpm。可执行: corepack enable && corepack prepare pnpm@latest --activate" >&2
  exit 1
}
export CI=true
pnpm install

echo "predev 完成。"
