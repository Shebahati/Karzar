#!/usr/bin/env bash
# Run on VPS only — validates maintenance nginx freeze (localhost, no external mutation).
set -euo pipefail
BASE="https://api.karzartools.com"
CURL_COMMON=(-sk --resolve "api.karzartools.com:443:127.0.0.1")

check503() {
  local path="$1"
  local code body
  code=$(curl "${CURL_COMMON[@]}" -o /tmp/kz_freeze_body -w '%{http_code}' -X POST "${BASE}${path}" \
    -H 'Content-Type: application/json' -d '{}')
  body=$(head -c 160 /tmp/kz_freeze_body)
  echo "POST ${path} HTTP=${code} body=${body}"
  test "$code" = "503"
  grep -q PURCHASE_CHECKOUT_TEMPORARILY_DISABLED /tmp/kz_freeze_body
}

check503 /api/v1/checkout
check503 /api/v1/payments/init

for path in /api/v1/payments/callback/sep /api/v1/payments/verify; do
  code=$(curl "${CURL_COMMON[@]}" -o /tmp/kz_up_body -w '%{http_code}' -X POST "${BASE}${path}" \
    -H 'Content-Type: application/json' -d '{}')
  body=$(head -c 100 /tmp/kz_up_body)
  echo "POST ${path} HTTP=${code} body_prefix=${body}"
  grep -q PURCHASE_CHECKOUT_TEMPORARILY_DISABLED /tmp/kz_up_body && exit 2
done

echo FREEZE_VERIFY_OK=1
