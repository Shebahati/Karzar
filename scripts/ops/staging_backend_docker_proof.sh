#!/usr/bin/env bash
# Build staging backend image from backend-only deploy context and verify hero pack SHA offline.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PROOF_TIMEOUT="${KARZAR_DOCKER_PROOF_TIMEOUT_SEC:-900}"
EXPECTED="$(tr -d ' \n' < "$ROOT/app/data/seeds/hero_design_r0.sha256")"
IMAGE="${KARZAR_STAGING_DOCKER_IMAGE:-karzar-sev1-staging-backend-proof:local}"
EVIDENCE="${KARZAR_DOCKER_PROOF_EVIDENCE:-$ROOT/audit/alembic-sev1-reconciliation-20261028/STAGING_BACKEND_DOCKER_PROOF.json}"

if ! command -v docker >/dev/null 2>&1; then
  echo "FATAL: docker CLI not found" >&2
  exit 2
fi
if [[ ! -S /var/run/docker.sock ]]; then
  echo "FATAL: independent Docker daemon required (/var/run/docker.sock missing)" >&2
  exit 2
fi

CTX=""
cleanup() {
  if [[ -n "$CTX" && -d "$CTX" && "${KARZAR_DOCKER_PROOF_KEEP_CONTEXT:-0}" != "1" ]]; then
    rm -rf "$CTX" || echo "WARN: failed to remove proof context $CTX" >&2
  fi
}
trap cleanup EXIT

CTX="$(bash "$ROOT/scripts/ops/build_staging_backend_deploy_context.sh")"

if ! timeout "$PROOF_TIMEOUT" docker build -f "$ROOT/deploy/staging/Dockerfile.staging" -t "$IMAGE" "$CTX"; then
  echo "FATAL: docker build failed or timed out after ${PROOF_TIMEOUT}s" >&2
  exit 3
fi

IMAGE_ID="$(docker image inspect --format '{{.Id}}' "$IMAGE")"
IMAGE_DIGEST="$(docker image inspect --format '{{index .RepoDigests 0}}' "$IMAGE" 2>/dev/null || true)"

ACTUAL="$(timeout 60 docker run --rm \
  --network none \
  --entrypoint python3 \
  "$IMAGE" \
  -c "import hashlib,pathlib;print(hashlib.sha256(pathlib.Path('/app/frontend/Storefront/public/hero-design.json').read_bytes()).hexdigest())")"

if [[ "$ACTUAL" != "$EXPECTED" ]]; then
  echo "FATAL: hero pack SHA mismatch in image: actual=$ACTUAL expected=$EXPECTED" >&2
  exit 4
fi

python3 - <<PY
import json, pathlib, datetime
payload = {
  "status": "STAGING_BACKEND_DOCKER_PROOF_OK",
  "timestamp_utc": datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
  "image": "$IMAGE",
  "image_id": "$IMAGE_ID",
  "image_repo_digest": "$IMAGE_DIGEST" or None,
  "hero_pack_sha256": "$ACTUAL",
  "context_path": "$CTX",
  "network_isolation": "none",
  "entrypoint_override": "python3",
}
pathlib.Path("$EVIDENCE").parent.mkdir(parents=True, exist_ok=True)
pathlib.Path("$EVIDENCE").write_text(json.dumps(payload, indent=2) + "\\n", encoding="utf-8")
print(json.dumps(payload, indent=2))
PY

printf 'STAGING_BACKEND_DOCKER_PROOF_OK image=%s id=%s sha256=%s evidence=%s\n' \
  "$IMAGE" "$IMAGE_ID" "$ACTUAL" "$EVIDENCE"
