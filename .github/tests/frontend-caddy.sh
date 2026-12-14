#!/usr/bin/env bash
# Checks the web and admin Caddyfiles: caching, missing-asset 404, SPA fallback, the
# per-client rate limit (default and env override) and its Compose wiring. Mounts each
# Caddyfile into a published image, so it tests this checkout's config, not the image's.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
WEB_IMAGE="${WEB_IMAGE:-makeplane/plane-frontend:preview}"
ADMIN_IMAGE="${ADMIN_IMAGE:-makeplane/plane-admin:preview}"
CONTAINERS=()
FAILURES=0
PORT=""

cleanup() { [ ${#CONTAINERS[@]} -eq 0 ] || docker rm -f "${CONTAINERS[@]}" >/dev/null 2>&1 || true; }
trap cleanup EXIT

pass() { echo "ok   - $1"; }
fail() { echo "FAIL - $1"; FAILURES=$((FAILURES + 1)); }
expect_eq() { if [ "$2" = "$3" ]; then pass "$1"; else fail "$1 (expected '$3', got '$2')"; fi; }

# start <image> <caddyfile> [env...] -> sets PORT. Called directly, not in $(...), so the
# CONTAINERS update reaches the EXIT trap.
start() {
  local image="$1" caddyfile="$2" name
  shift 2
  name="caddy-test-$RANDOM$RANDOM"
  local env_args=()
  for e in "$@"; do env_args+=(-e "$e"); done
  docker run -d --name "$name" -p 127.0.0.1::3000 ${env_args[@]+"${env_args[@]}"} \
    -v "$caddyfile:/etc/caddy/Caddyfile:ro" "$image" >/dev/null
  CONTAINERS+=("$name")
  PORT="$(docker port "$name" 3000/tcp | head -n1 | sed 's/.*://')"
  for _ in $(seq 1 50); do
    # Poll from inside the container so readiness does not spend the host client's budget.
    docker exec "$name" curl -fs -o /dev/null http://127.0.0.1:3000/ && break
    sleep 0.2
  done
}

status() { curl -s -o /dev/null -w '%{http_code}' "$1"; }
header() { curl -s -o /dev/null -D - "$1" | tr -d '\r' | awk -v h="$(echo "$2" | tr '[:upper:]' '[:lower:]')" 'tolower($1)==h":"{sub(/^[^:]*: */,""); print; exit}'; }

# burst <base-url> <count> <path-list-file> -> prints "<200s> <429s>"
burst() {
  head -n "$2" "$3" | sed "s|^|$1|" | xargs -P 32 -n 1 curl -s -o /dev/null -w '%{http_code}\n' \
    | awk '$1==200{ok++} $1==429{limited++} END{printf "%d %d\n", ok, limited}'
}

check_frontend() {
  local label="$1" image="$2" caddyfile="$3" asset_dir="$4" route="$5" env_var="$6"
  local list base asset

  if docker run --rm -v "$caddyfile:/etc/caddy/Caddyfile:ro" --entrypoint caddy "$image" \
    validate --config /etc/caddy/Caddyfile >/dev/null 2>&1; then
    pass "$label: Caddyfile is valid"
  else
    fail "$label: Caddyfile is valid"
  fi

  list="$(mktemp)"
  docker run --rm --entrypoint ls "$image" "/usr/share/caddy/html$asset_dir" | sed "s|^|$asset_dir/|" >"$list"
  asset="$(head -n1 "$list")"

  start "$image" "$caddyfile"
  base="http://127.0.0.1:$PORT"
  expect_eq "$label: existing asset status" "$(status "$base$asset")" 200
  expect_eq "$label: existing asset is cached as immutable" "$(header "$base$asset" Cache-Control)" "public, max-age=31536000, immutable"
  expect_eq "$label: missing asset returns 404" "$(status "$base$asset_dir/missing-0000000.js")" 404
  expect_eq "$label: missing asset is not stored" "$(header "$base$asset_dir/missing-0000000.js" Cache-Control)" "no-store"
  expect_eq "$label: SPA route falls back to index.html" "$(header "$base$route" Content-Type)" "text/html; charset=utf-8"
  expect_eq "$label: SPA route revalidates" "$(header "$base$route" Cache-Control)" "no-cache"
  # A cold load is a few hundred files; 600 is twice the old limit and far below the default.
  expect_eq "$label: default limit lets 600 requests through" "$(burst "$base" 600 "$list")" "600 0"

  start "$image" "$caddyfile" "$env_var=20"
  expect_eq "$label: $env_var=20 allows 20 of 25 requests" "$(burst "http://127.0.0.1:$PORT" 25 "$list")" "20 5"
  rm -f "$list"
}

check_frontend web "$WEB_IMAGE" "$REPO_ROOT/apps/web/caddy/Caddyfile" /assets /some-workspace/projects/ WEB_ASSET_RATE_LIMIT
check_frontend admin "$ADMIN_IMAGE" "$REPO_ROOT/apps/admin/caddy/Caddyfile" /god-mode/assets /god-mode/general/ ADMIN_ASSET_RATE_LIMIT

compose="$REPO_ROOT/deployments/cli/community/docker-compose.yml"
render() { docker compose -f "$compose" config --format json 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin)['services']['$1']['environment']['$2'])"; }
expect_eq "compose: web limit defaults to 3000" "$(unset WEB_ASSET_RATE_LIMIT; render web WEB_ASSET_RATE_LIMIT)" 3000
expect_eq "compose: admin limit defaults to 3000" "$(unset ADMIN_ASSET_RATE_LIMIT; render admin ADMIN_ASSET_RATE_LIMIT)" 3000
expect_eq "compose: web limit override reaches the service" "$(export WEB_ASSET_RATE_LIMIT=900; render web WEB_ASSET_RATE_LIMIT)" 900
expect_eq "compose: admin limit override reaches the service" "$(export ADMIN_ASSET_RATE_LIMIT=900; render admin ADMIN_ASSET_RATE_LIMIT)" 900
expect_eq "variables.env: web default matches compose" "$(grep -E '^WEB_ASSET_RATE_LIMIT=' "$REPO_ROOT/deployments/cli/community/variables.env" | cut -d= -f2)" 3000
expect_eq "variables.env: admin default matches compose" "$(grep -E '^ADMIN_ASSET_RATE_LIMIT=' "$REPO_ROOT/deployments/cli/community/variables.env" | cut -d= -f2)" 3000

if [ "$FAILURES" -gt 0 ]; then
  echo "$FAILURES check(s) failed"
  exit 1
fi
echo "all checks passed"
