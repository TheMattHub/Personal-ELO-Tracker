#!/usr/bin/env bash
# Publishes the app to Cloudflare. Needs CLOUDFLARE_API_TOKEN, CLOUDFLARE_ACCOUNT_ID and
# SETUP_CODE, plus uv and Node 22.19+. Data stays where it is: deploying never touches it.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
: "${SETUP_CODE:?Set SETUP_CODE: the code that creates the first account}"

python3 "$root/scripts/build_cloudflare.py"
(cd "$root/cloudflare/front" && npm ci --no-audit --no-fund)

cd "$root/cloudflare/app"
uv run pywrangler deploy
printf '%s' "$SETUP_CODE" | uv run pywrangler secret put SETUP_CODE

cd "$root/cloudflare/front"
npx wrangler deploy
