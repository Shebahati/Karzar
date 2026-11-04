#!/usr/bin/env bash
# VPS-only: validate maintenance nginx checkout freeze without POST to SEP routes.
set -euo pipefail

NGINX_SITE="/etc/nginx/sites-enabled/karzar"
MARKER="karzar-maintenance-checkout-freeze BEGIN"

if ! sudo test -r "${NGINX_SITE}"; then
  echo "BLOCKER: cannot read ${NGINX_SITE}"
  exit 1
fi

# Freeze marker must exist exactly once in the live site file.
count="$(sudo grep -c "${MARKER}" "${NGINX_SITE}" || true)"
if [[ "${count}" -ne 1 ]]; then
  echo "BLOCKER: expected exactly one freeze marker, got ${count}"
  exit 1
fi

# Effective config must expose 503 stubs for purchase-init paths only.
for loc in "/api/v1/checkout" "/api/v1/payments/init"; do
  sudo nginx -T 2>/dev/null | grep -A5 "location = ${loc}" | grep -q 'return 503' || {
    echo "BLOCKER: ${loc} missing nginx return 503 in effective config"
    exit 1
  }
done

# SEP callback/verify must not be stubbed with the maintenance JSON body.
if sudo nginx -T 2>/dev/null | grep -A5 'location = /api/v1/payments/callback/sep' | grep -q 'PURCHASE_CHECKOUT_TEMPORARILY_DISABLED'; then
  echo "BLOCKER: SEP callback route appears frozen"
  exit 1
fi
if sudo nginx -T 2>/dev/null | grep -A5 'location = /api/v1/payments/verify' | grep -q 'PURCHASE_CHECKOUT_TEMPORARILY_DISABLED'; then
  echo "BLOCKER: SEP verify route appears frozen"
  exit 1
fi

sudo nginx -t >/dev/null

BODY_FILE="$(mktemp)"
chmod 600 "${BODY_FILE}"
trap 'rm -f "${BODY_FILE}"' EXIT

CURL=(curl -sS --resolve "api.karzartools.com:443:127.0.0.1")
for path in /api/v1/checkout /api/v1/payments/init; do
  code="$("${CURL[@]}" -o "${BODY_FILE}" -w '%{http_code}' -X POST \
    "https://api.karzartools.com${path}" \
    -H 'Content-Type: application/json' -d '{}')"
  echo "POST ${path} HTTP=${code}"
  test "${code}" = "503"
  grep -q PURCHASE_CHECKOUT_TEMPORARILY_DISABLED "${BODY_FILE}"
done

echo FREEZE_VERIFY_OK=1
