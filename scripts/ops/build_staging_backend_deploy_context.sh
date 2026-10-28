#!/usr/bin/env bash
# Build an isolated backend-only deploy context (mirrors live /opt/karzar/Karzar rsync).
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
SCRIPT="${ROOT}/deploy/staging/scripts/deploy-tree-lib.sh"
# shellcheck source=/dev/null
source "$SCRIPT"

OUT_DIR="${1:-}"
if [[ -z "$OUT_DIR" ]]; then
  OUT_DIR="$(mktemp -d "${TMPDIR:-/tmp}/karzar-backend-ctx.XXXXXX")"
fi
mkdir -p "$OUT_DIR"

mapfile -d '' _ex < <(karzar_backend_rsync_excludes)
rsync -a "${_ex[@]}" "${ROOT}/" "${OUT_DIR}/"

if [[ -d "${OUT_DIR}/frontend" ]]; then
  echo "FATAL: backend context must not include frontend/" >&2
  exit 2
fi
if [[ ! -f "${OUT_DIR}/app/data/seeds/hero_design_r0.json" ]]; then
  echo "FATAL: hero seed missing from backend context" >&2
  exit 2
fi

printf '%s\n' "$OUT_DIR"
