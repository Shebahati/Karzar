#!/usr/bin/env bash
# Read-only gate: legacy full-deploy scripts cannot preserve Home Layout.
set -euo pipefail

names="$(docker container ls -a --format '{{.Names}}')" || {
  echo "LEGACY_DEPLOY_BLOCKED: cannot enumerate containers" >&2
  exit 5
}
for name in karzar_shop karzar_admin; do
  if ! grep -Fxq "$name" <<< "$names"; then
    continue
  fi
  mounts="$(docker inspect --type container --format '{{range .Mounts}}{{println .Destination}}{{end}}' "$name")" || {
    echo "LEGACY_DEPLOY_BLOCKED: cannot inspect $name" >&2
    exit 5
  }
  if grep -Fxq '/app/runtime/home-layout' <<< "$mounts"; then
    echo "LEGACY_DEPLOY_BLOCKED: $name has a persistent Home Layout mount." >&2
    echo "Use a reviewed API-only release and mount-preserving Storefront/Admin-only workflows." >&2
    exit 5
  fi
done
echo "LEGACY_DEPLOY_MOUNT_PREFLIGHT=PASS"
