#!/usr/bin/env bash
# VPS-only: validate maintenance nginx checkout freeze without POST to SEP routes.
set -euo pipefail

NGINX_SITE="/etc/nginx/sites-enabled/karzar"
MARKER_BEGIN="# karzar-maintenance-checkout-freeze BEGIN"
MARKER_END="# karzar-maintenance-checkout-freeze END"
FREEZE_JSON="PURCHASE_CHECKOUT_TEMPORARILY_DISABLED"

if ! sudo test -r "${NGINX_SITE}"; then
  echo "BLOCKER: cannot read ${NGINX_SITE}"
  exit 1
fi

CONFIG="$(sudo cat "${NGINX_SITE}")"

python3 - "${CONFIG}" <<'PY'
import sys

config = sys.argv[1]
begin = "# karzar-maintenance-checkout-freeze BEGIN"
end = "# karzar-maintenance-checkout-freeze END"
api_name = "server_name api.karzartools.com;"
store_name = "server_name karzartools.com;"

if config.count(begin) != 1 or config.count(end) != 1:
    raise SystemExit(
        f"BLOCKER: expected exactly one BEGIN/END pair, got begin={config.count(begin)} end={config.count(end)}"
    )


def extract_server_containing(text: str, needle: str) -> str:
    idx = text.find(needle)
    if idx < 0:
        return ""
    start = text.rfind("server {", 0, idx)
    if start < 0:
        raise SystemExit(f"BLOCKER: no server opening before {needle!r}")
    depth = 0
    i = start
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
        i += 1
    raise SystemExit("BLOCKER: unbalanced braces in nginx config")


api = extract_server_containing(config, api_name)
if not api:
    raise SystemExit("BLOCKER: api.karzartools.com server block not found")
if begin not in api or end not in api:
    raise SystemExit("BLOCKER: freeze markers must live inside api.karzartools.com server block")
if api.index(begin) >= api.index(end):
    raise SystemExit("BLOCKER: freeze BEGIN must precede END in API server block")

store = extract_server_containing(config, store_name)
if store and begin in store:
    raise SystemExit("BLOCKER: freeze markers must not appear in karzartools.com server block")

for loc in ("/api/v1/checkout", "/api/v1/payments/init"):
    if f"location = {loc}" not in api:
        raise SystemExit(f"BLOCKER: missing location = {loc} in API server block")
    segment = api.split(f"location = {loc}", 1)[1].split("}", 1)[0]
    if "return 503" not in segment or "PURCHASE_CHECKOUT_TEMPORARILY_DISABLED" not in segment:
        raise SystemExit(f"BLOCKER: {loc} missing 503 maintenance stub in API server block")

print("NGINX_SOURCE_API_FREEZE_OK=1")
PY

NGINX_EFFECTIVE="$(sudo nginx -T 2>/dev/null)"
python3 - "${NGINX_EFFECTIVE}" <<'PY'
import sys

text = sys.argv[1]
needle = "server_name api.karzartools.com;"
idx = text.find(needle)
if idx < 0:
    raise SystemExit("BLOCKER: api server not found in nginx -T")
rest = text[idx:]
next_srv = rest.find("\n    server_name ", len(needle))
api_cfg = rest[: next_srv if next_srv > 0 else len(rest)]

for loc in ("/api/v1/checkout", "/api/v1/payments/init"):
    if f"location = {loc}" not in api_cfg:
        raise SystemExit(f"BLOCKER: effective config missing {loc}")
    seg = api_cfg.split(f"location = {loc}", 1)[1].split("}", 1)[0]
    if "return 503" not in seg:
        raise SystemExit(f"BLOCKER: effective {loc} missing return 503")

for forbidden in ("/api/v1/payments/callback/sep", "/api/v1/payments/verify"):
    if f"location = {forbidden}" in api_cfg:
        seg = api_cfg.split(f"location = {forbidden}", 1)[1].split("}", 1)[0]
        if "PURCHASE_CHECKOUT_TEMPORARILY_DISABLED" in seg:
            raise SystemExit(f"BLOCKER: {forbidden} appears nginx-frozen")

print("NGINX_EFFECTIVE_API_FREEZE_OK=1")
PY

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
  grep -q "${FREEZE_JSON}" "${BODY_FILE}"
done

echo FREEZE_VERIFY_OK=1
