#!/usr/bin/env bash
# Build staging backend image from backend-only deploy context and verify hero pack SHA.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
CTX="$(bash "$ROOT/scripts/ops/build_staging_backend_deploy_context.sh")"
IMAGE="${KARZAR_STAGING_DOCKER_IMAGE:-karzar-sev1-staging-backend-proof:local}"
EXPECTED="$(tr -d ' \n' < "$ROOT/app/data/seeds/hero_design_r0.sha256")"

docker build -f "$ROOT/deploy/staging/Dockerfile.staging" -t "$IMAGE" "$CTX"
ACTUAL="$(docker run --rm "$IMAGE" python3 -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('/app/frontend/Storefront/public/hero-design.json').read_bytes()).hexdigest())")"

if [[ "$ACTUAL" != "$EXPECTED" ]]; then
  echo "FATAL: hero pack SHA mismatch in image: actual=$ACTUAL expected=$EXPECTED" >&2
  exit 2
fi

printf 'STAGING_BACKEND_DOCKER_PROOF_OK image=%s sha256=%s context=%s\n' "$IMAGE" "$ACTUAL" "$CTX"
