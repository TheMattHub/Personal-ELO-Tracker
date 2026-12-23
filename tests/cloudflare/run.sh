#!/usr/bin/env bash
# Needs Node 22.13+ and either pip or uv. Prints "Cloudflare runtime test passed".
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$here/../.."
packages="$here/.packages"
python="${PYTHON:-python3}"
[ -x "$root/.venv/bin/python" ] && python="$root/.venv/bin/python"

if [ ! -d "$packages" ] || [ "$root/requirements.txt" -nt "$packages" ]; then
  rm -rf "$packages"
  if command -v uv > /dev/null; then
    uv pip install --quiet --python "$python" --target "$packages" -r "$root/requirements.txt"
  else
    "$python" -m pip install --quiet --target "$packages" -r "$root/requirements.txt"
  fi
  # MarkupSafe falls back to plain Python without its native module for this machine.
  find "$packages" -name "*.so" -delete
fi
[ -d "$here/node_modules" ] || (cd "$here" && npm install --silent --no-audit --no-fund)
"$python" "$root/scripts/build_cloudflare.py"
node --no-warnings "$here/run.mjs" "$packages"
