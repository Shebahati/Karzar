#!/usr/bin/env bash
# VPS-only: confirm nginx purchase freeze removed (no checkout POST smoke test).
set -euo pipefail

NGINX_SITE="/etc/nginx/sites-enabled/karzar"
MARKER_BEGIN="# karzar-maintenance-checkout-freeze BEGIN"
MARKER_END="# karzar-maintenance-checkout-freeze END"

if sudo grep -qF "${MARKER_BEGIN}" "${NGINX_SITE}" 2>/dev/null; then
  echo "BLOCKER: maintenance freeze BEGIN still present in ${NGINX_SITE}"
  exit 1
fi
if sudo grep -qF "${MARKER_END}" "${NGINX_SITE}" 2>/dev/null; then
  echo "BLOCKER: maintenance freeze END still present in ${NGINX_SITE}"
  exit 1
fi

if sudo nginx -T 2>/dev/null | grep -q 'karzar-maintenance-checkout-freeze'; then
  echo "BLOCKER: maintenance freeze marker still present in effective nginx config"
  exit 1
fi

for loc in "/api/v1/checkout" "/api/v1/payments/init"; do
  if sudo nginx -T 2>/dev/null | grep -A6 "location = ${loc}" | grep -q 'PURCHASE_CHECKOUT_TEMPORARILY_DISABLED'; then
    echo "BLOCKER: ${loc} still nginx-frozen"
    exit 1
  fi
done

sudo nginx -t >/dev/null

curl -sS --fail "https://api.karzartools.com/api/v1/commerce/purchase-status" \
  | grep -q '"purchase_checkout_enabled":true'

echo UNFREEZE_VERIFY_OK=1
