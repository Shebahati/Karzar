#!/usr/bin/env bash
set -euo pipefail
BASE="https://api.karzartools.com"
CURL_COMMON=(-sk --resolve "api.karzartools.com:443:127.0.0.1")
code=$(curl "${CURL_COMMON[@]}" -o /tmp/kz_unfreeze_body -w '%{http_code}' -X POST "${BASE}/api/v1/checkout" \
  -H 'Content-Type: application/json' -d '{}')
body=$(head -c 120 /tmp/kz_unfreeze_body)
echo "POST checkout HTTP=${code} body=${body}"
test "$code" != "503"
grep -q PURCHASE_CHECKOUT_TEMPORARILY_DISABLED /tmp/kz_unfreeze_body && exit 2
curl -sf "${BASE}/api/v1/commerce/purchase-status" | grep -q '"purchase_checkout_enabled":true'
echo UNFREEZE_VERIFY_OK=1
