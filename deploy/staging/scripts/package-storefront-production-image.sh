#!/usr/bin/env bash
# Package a built shop image tarball + sha256 for GitHub Actions artifact handoff.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=storefront-only-deploy-lib.sh
source "${SCRIPT_DIR}/storefront-only-deploy-lib.sh"

: "${GITHUB_SHA:?GITHUB_SHA is required}"
: "${OUT_DIR:?OUT_DIR required}"

karzar_assert_sha40 "$GITHUB_SHA"
mkdir -p "$OUT_DIR"

SHOP_TAG="$(karzar_storefront_only_shop_tag "$GITHUB_SHA")"
bash "${SCRIPT_DIR}/build-storefront-production-image.sh"

bundle="${OUT_DIR}/${KARZAR_STOREFRONT_ONLY_BUNDLE}"
docker save -o "$bundle" "$SHOP_TAG"
digest="$(sha256sum "$bundle" | awk '{print $1}')"
printf '%s  %s\n' "$digest" "$KARZAR_STOREFRONT_ONLY_BUNDLE" > "${OUT_DIR}/${KARZAR_STOREFRONT_ONLY_CHECKSUM}"

karzar_write_storefront_only_handoff_marker "$OUT_DIR" "$GITHUB_SHA" "$digest" "$SHOP_TAG" "package"

echo "STOREFRONT_IMAGE_PACKAGED sha=${GITHUB_SHA} digest=${digest} tag=${SHOP_TAG}"
