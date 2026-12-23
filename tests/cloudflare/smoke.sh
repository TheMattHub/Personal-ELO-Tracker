#!/usr/bin/env bash
# Starts both Workers in Cloudflare's local runtime and signs the first person up.
# Needs uv and Node 22.19+, and network access to index.pyodide.org and cdn.jsdelivr.net.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd)"
app="$root/cloudflare/app"
front="$root/cloudflare/front"
port="${PORT:-8787}"
base="http://localhost:$port"
work="$(mktemp -d)"
export WRANGLER_SEND_METRICS=false

[ -d "$front/node_modules" ] || (cd "$front" && npm ci --no-audit --no-fund)
python3 "$root/scripts/build_cloudflare.py"
(cd "$app" && uv run pywrangler sync)
[ -f "$app/.dev.vars" ] || echo "SETUP_CODE=gambit" > "$app/.dev.vars"

(cd "$front" && exec node_modules/.bin/wrangler dev -c wrangler.jsonc -c "$app/wrangler.jsonc" \
  --port "$port" --persist-to "$work/state") > "$work/dev.log" 2>&1 &
server=$!
finish() {
  code=$?
  kill "$server" 2> /dev/null || true
  [ "$code" = 0 ] || tail -n 80 "$work/dev.log"
  rm -rf "$work"
}
trap finish EXIT

for _ in $(seq 20); do
  curl --silent --fail --max-time 20 "$base/healthz" > /dev/null && break
  kill -0 "$server"
  sleep 1
done

check() { # check <description> <expected> <actual>
  [ "$2" = "$3" ] || { echo "FAILED: $1: expected $2, got $3"; exit 1; }
  echo "ok: $1"
}
status() { curl --silent --output /dev/null --write-out '%{http_code}' "$@"; }
post() { status -b "$work/jar" -c "$work/jar" -H "Sec-Fetch-Site: same-origin" "$@"; }

check "health" '{"status":"ok"}' "$(curl --silent "$base/healthz" | tr -d ' \n')"
check "first page" 200 "$(status "$base/")"
check "stylesheet" 200 "$(status "$base/static/css/base.css")"
person=(--data-urlencode "name=Matteo" --data "email=admin@elo.test&password=password123")
check "wrong setup code" 200 "$(post "${person[@]}" --data setup_code=wrong "$base/register")"
check "sign up" 302 "$(post "${person[@]}" --data setup_code=gambit "$base/register")"
# The cookie is marked Secure and this address is plain http, so pass it by hand.
session() { awk '$6 == "session" { print "session=" $7 }' "$work/jar"; }
cookie="$(session)"
check "account page" 200 "$(status -H "Cookie: $cookie" "$base/account")"
check "forged request" 403 "$(status -H "Cookie: $cookie" -H "Sec-Fetch-Site: cross-site" --data name=x "$base/groups/create")"
check "import" 302 "$(status -c "$work/jar" -H "Cookie: $cookie" -H "Sec-Fetch-Site: same-origin" \
  -F "snapshot_file=@$root/demo-data/sample-snapshot.json" "$base/system/data")"
# The import gives the admin a new id, and with it a new session.
cookie="$(session)"
check "import kept" 200 "$(status -H "Cookie: $cookie" "$base/system/data")"
check "matches imported" 1 "$(curl --silent -H "Cookie: $cookie" "$base/system/data" | grep -c -m1 'Lunch Break Chess Club')"
check "new group" 302 "$(status -H "Cookie: $cookie" -H "Sec-Fetch-Site: same-origin" \
  --data "name=Smoke&slug=smoke&description=&company_domain=&starting_rating=1200&default_k_factor=24" "$base/groups/create")"
public="$(sed -n 's/.*"PUBLIC_URL": "\([^"]*\)".*/\1/p' "$app/wrangler.jsonc")"
check "live game" "pushed" "$(node "$root/tests/cloudflare/live.mjs" "$base/groups/smoke/play" "$cookie" "$public")"
check "demo club" 302 "$(status -c "$work/guest" -H "Sec-Fetch-Site: same-origin" -X POST "$base/demo")"
guest="$(awk '$6 == "session" { print "session=" $7 }' "$work/guest")"
check "demo page" 1 "$(curl --silent --location -H "Cookie: $guest" "$base/" | grep -c -m1 'This is a demo')"
check "nightly clean-up" 200 "$(status "$base/cdn-cgi/handler/scheduled")"
echo "Cloudflare smoke test passed"
