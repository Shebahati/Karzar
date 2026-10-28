#!/usr/bin/env bash
# DASQUA / brand PLP smoke checks for Storefront loopback or public HTTPS.
# Does not mutate containers. Captures HTTP codes and minimal render evidence.
set -euo pipefail

SHOP_BASE="${SHOP_BASE:-http://127.0.0.1:3000}"
# Live API brand id=4 slug (attested 2026-10-28 production); not the alias "dasqua".
DASQUA_BRAND_SLUG="${DASQUA_BRAND_SLUG:-dasqua-|-داسکوا}"
DASQUA_BRAND_ID="${DASQUA_BRAND_ID:-4}"
READINESS_DEADLINE_SEC="${READINESS_DEADLINE_SEC:-120}"
CONNECT_TIMEOUT_SEC="${CONNECT_TIMEOUT_SEC:-5}"
MAX_TIME_SEC="${MAX_TIME_SEC:-45}"

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
ENCODED_SLUG="$(python3 - <<PY
import urllib.parse
print(urllib.parse.quote("""${DASQUA_BRAND_SLUG}""", safe=""))
PY
)"

curl_base=(curl -sS --compressed --connect-timeout "$CONNECT_TIMEOUT_SEC" --max-time "$MAX_TIME_SEC")
if [[ -n "${STAGING_HTTP_PROBE_HOST:-}" ]]; then
  curl_base+=(-H "Host: ${STAGING_HTTP_PROBE_HOST}" -H "X-Forwarded-Proto: https")
fi

http_code() {
  local url="$1"
  "${curl_base[@]}" -o /dev/null -w '%{http_code}' "$url" 2>/dev/null || echo "000"
}

count_product_markers() {
  local url="$1"
  local html
  html="$("${curl_base[@]}" "$url" 2>/dev/null || true)"
  python3 -c '
import sys
html = sys.stdin.read()
product_paths = html.count("/product/")
prices = html.count("base_price")
score = max(product_paths // 2, prices)
print(score)
' <<<"$html"
}

check_url() {
  local label="$1"
  local path="$2"
  local min_cards="${3:-1}"
  local url="${SHOP_BASE}${path}"
  local code
  code="$(http_code "$url")"
  local cards="0"
  if [[ "$code" == "200" ]]; then
    cards="$(count_product_markers "$url")"
  fi
  echo "CHECK label=${label} code=${code} product_markers=${cards} url=${url}"
  if [[ "$code" != "200" ]]; then
    return 1
  fi
  if [[ "$cards" -lt "$min_cards" ]]; then
    echo "FAIL: expected at least ${min_cards} embedded product markers for ${label}" >&2
    return 1
  fi
  return 0
}

fail=0
check_url "catalog_brand4_p1" "/catalog?brand=${DASQUA_BRAND_ID}" 10 || fail=1
check_url "catalog_brand4_p2" "/catalog?brand=${DASQUA_BRAND_ID}&page=2" 10 || fail=1
check_url "brand_hub_p1" "/brands/${ENCODED_SLUG}" 10 || fail=1
check_url "brand_hub_p2" "/brands/${ENCODED_SLUG}?page=2" 10 || fail=1

# Document common false-negative: alias slug is NOT registered in API.
alias_code="$(http_code "${SHOP_BASE}/brands/dasqua")"
echo "INFO alias_slug_dasqua code=${alias_code} (404 expected unless API adds alias)"

if [[ "$fail" -ne 0 ]]; then
  echo "DASQUA_SMOKE=FAIL" >&2
  if [[ -n "${WAIT_DOCKER_CONTAINER:-}" ]]; then
    docker logs --tail=200 "$WAIT_DOCKER_CONTAINER" >&2 || true
  fi
  exit 1
fi

echo "DASQUA_SMOKE=PASS shop_base=${SHOP_BASE} slug=${DASQUA_BRAND_SLUG}"
