#!/usr/bin/env bash
# Read-only smoke checks for Storefront-only deploy (candidate or live karzar_shop).
# Usage: SHOP_BASE=... API_READY_URL=... bash smoke-storefront-only-deploy.sh candidate|live
set -euo pipefail

PHASE="${1:?phase required (candidate|live)}"
SHOP_BASE="${SHOP_BASE:?SHOP_BASE required}"
API_READY_URL="${API_READY_URL:-https://api.karzartools.com/ready}"
ADMIN_BASE="${ADMIN_BASE:-http://127.0.0.1:3001}"
PUBLIC_SITE="${PUBLIC_SITE:-https://www.karzartools.com}"

fail=0
check() {
  local name="$1" url="$2"
  shift 2
  local expect=("${@:-200}")
  local code
  code="$(curl -sS -o /dev/null -w '%{http_code}' "$url" || echo 000)"
  local ok=0 e
  for e in "${expect[@]}"; do
    if [[ "$code" == "$e" ]]; then ok=1; break; fi
  done
  if [[ "$ok" -eq 1 ]]; then
    echo "OK  ${PHASE} ${name} (${code}) ${url}"
  else
    echo "FAIL ${PHASE} ${name} (got ${code}) ${url}" >&2
    fail=1
  fi
}

check "shop_home" "${SHOP_BASE}/"
check "shop_catalog" "${SHOP_BASE}/catalog"
check "api_ready" "${API_READY_URL}"
check "admin_login" "${ADMIN_BASE}/login"

html="$(mktemp)"
if curl -sS -o "$html" "${SHOP_BASE}/"; then
  if grep -q '_next/static' "$html"; then
    echo "OK  ${PHASE} shop_has_next_static"
  else
    echo "FAIL ${PHASE} shop_has_next_static" >&2
    fail=1
  fi
else
  echo "FAIL ${PHASE} shop_home_body" >&2
  fail=1
fi
rm -f "$html"

assert_checkout_bundle() {
  local chunk_url code body
  chunk_url="$(curl -sS "${SHOP_BASE}/" | grep -oE '/_next/static/chunks/[^" ]+\.js' | head -1 || true)"
  if [[ -z "$chunk_url" ]]; then
    echo "FAIL ${PHASE} checkout_bundle_missing_chunk_url" >&2
    fail=1
    return
  fi
  body="$(mktemp)"
  code="$(curl -sS -o "$body" -w '%{http_code}' "${SHOP_BASE}${chunk_url}" || echo 000)"
  if [[ "$code" != "200" ]]; then
    echo "FAIL ${PHASE} checkout_chunk (${code})" >&2
    rm -f "$body"
    fail=1
    return
  fi
  if grep -qE 'CHECKOUT_SEND_ACQUISITION[:\" ]*true|NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION.*true' "$body"; then
    echo "FAIL ${PHASE} checkout_acquisition_enabled_in_bundle" >&2
    fail=1
  else
    echo "OK  ${PHASE} checkout_acquisition_disabled_in_bundle"
  fi
  rm -f "$body"
}
assert_checkout_bundle

if [[ "$PHASE" == "live" ]]; then
  check "public_home" "${PUBLIC_SITE}/"
  rev="$(docker inspect karzar_shop --format '{{ index .Config.Labels "org.opencontainers.image.revision" }}' 2>/dev/null || echo unknown)"
  echo "DIAG live_shop_revision=${rev}"
  status="$(docker inspect karzar_shop --format '{{.State.Status}}' 2>/dev/null || echo missing)"
  if [[ "$status" != "running" ]]; then
    echo "FAIL live container not running (${status})" >&2
    fail=1
  else
    echo "OK  live_shop_running"
  fi
fi

if [[ "$fail" -ne 0 ]]; then
  exit 1
fi
echo "SMOKE_STOREFRONT_ONLY_OK phase=${PHASE} shop_base=${SHOP_BASE} api_ready=${API_READY_URL}"
