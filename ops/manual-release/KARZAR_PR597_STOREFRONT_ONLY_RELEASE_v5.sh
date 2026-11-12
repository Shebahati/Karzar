#!/usr/bin/env bash
# KARZAR Issue #354 / PR #597 — manual Storefront-only rollout without GitHub Actions.
# Runs on the operator's Ubuntu workstation (not the VPS).
# v5: pinned PR #597 merge, local main via VPS bare mirror, old safe release gates.
# Uses the repo's own build, package, validate-only and deploy scripts.
# No DB migration, Backend/Admin/Redis restart, or Nginx modification.
set -Eeuo pipefail
umask 077

SHA='f0967930c382d98a7878a331ef27b04ca970a333'
FEATURE_SHA='c5738e562a7d5e51feb58692fe6cd5453086c324'
HOTFIX_SHA='dce2eb8c289a8e7fa8cf0174592377e14780cd5a'
ROOT="${HOME}/Projects/Karzar-worktrees/issue-354-taxonomy-phase1"
HOST_ALIAS="${KARZAR_DEPLOY_HOST:-karzar-vps}"
# Do not rely on SSH config's `User`, which might silently connect as root.
# Repo's official self-hosted release tooling is designed for a non-root user
# (often github-runner). Set KARZAR_DEPLOY_SSH_USER only after checking the VPS.
DEPLOY_SSH_USER="${KARZAR_DEPLOY_SSH_USER:-}"
if [[ -z "$DEPLOY_SSH_USER" ]]; then
  echo 'BLOCKED: set KARZAR_DEPLOY_SSH_USER to an authorized non-root VPS account.' >&2
  echo 'Read-only check: ssh karzar-vps "id -un; id -u; getent passwd github-runner || true"' >&2
  exit 7
fi
if [[ "$DEPLOY_SSH_USER" == root || ! "$DEPLOY_SSH_USER" =~ ^[a-z_][a-z0-9_-]*[$]?$ ]]; then
  echo "BLOCKED: invalid/non-permitted deploy SSH username: $DEPLOY_SSH_USER" >&2
  exit 7
fi
MODE="${1:---validate-only}"
case "$MODE" in
  --validate-only|--deploy) ;;
  *) echo 'Usage: bash KARZAR_PR597_STOREFRONT_ONLY_RELEASE_v5.sh [--validate-only|--deploy]' >&2; exit 2 ;;
esac

# Workflow has a deployment-freeze gate. The manual path MUST NOT silently bypass it.
# Confirm it from the authoritative repository/operations source before setting false.
if [[ "${KARZAR_DEPLOY_FREEZE:-unverified}" != 'false' ]]; then
  echo 'BLOCKED: verify that KARZAR_DEPLOY_FREEZE=false in repository/operations settings.' >&2
  echo 'After verification, export KARZAR_DEPLOY_FREEZE=false and rerun.' >&2
  exit 3
fi

# Avoid a repeat of the local ENOSPC failure during build/log/image packaging.
FREE_KB="$(df -Pk "$HOME/Downloads" | awk 'NR==2 {print $4}')"
if [[ ! "$FREE_KB" =~ ^[0-9]+$ ]] || (( FREE_KB < 3145728 )); then
  echo "BLOCKED: at least 3 GiB free required on local Downloads filesystem; available_kb=$FREE_KB" >&2
  echo 'Inspect Docker unused *build cache* only; do not prune images, volumes, or running containers.' >&2
  exit 19
fi

for tool in git ssh scp tar docker node npm sha256sum timeout curl; do
  command -v "$tool" >/dev/null || { echo "BLOCKED: missing $tool" >&2; exit 4; }
done
docker buildx version >/dev/null || { echo 'BLOCKED: docker buildx unavailable' >&2; exit 4; }
DOCKER_ROOT="$(docker info --format '{{.DockerRootDir}}')"
DOCKER_FREE_KB="$(df -Pk "$DOCKER_ROOT" | awk 'NR==2 {print $4}')"
if [[ ! "$DOCKER_FREE_KB" =~ ^[0-9]+$ ]] || (( DOCKER_FREE_KB < 2097152 )); then
  echo "BLOCKED: Docker data root has less than 2 GiB free (root=$DOCKER_ROOT, available_kb=$DOCKER_FREE_KB)" >&2
  exit 19
fi

cd "$ROOT"
[[ "$(git branch --show-current)" == 'issue/354-buyer-navigation' ]] || {
  echo 'BLOCKED: wrong operator worktree branch' >&2; exit 5;
}
[[ -z "$(git status --porcelain)" ]] || { echo 'BLOCKED: operator worktree dirty' >&2; exit 5; }

# Identity check comes BEFORE remote mirror updates. No production container writes.
SSH=(ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8 -l "$DEPLOY_SSH_USER" "$HOST_ALIAS")
SCP=(scp -o BatchMode=yes -o StrictHostKeyChecking=yes)
SCP_TARGET="${DEPLOY_SSH_USER}@${HOST_ALIAS}"
"${SSH[@]}" 'set -eu
  echo "REMOTE_IDENTITY user=$(id -un) uid=$(id -u) hostname=$(hostname)"
  test "$(hostname)" = "srv5944957438" || { echo "BLOCKED: wrong VPS hostname"; exit 10; }
  test "$(id -u)" -ne 0 || { echo "BLOCKED: use non-root deploy user"; exit 11; }
  test "${KARZAR_DEPLOY_FREEZE:-false}" != true || { echo "BLOCKED: remote deployment freeze"; exit 12; }
  for n in karzar_shop lathe_api karzar_admin lathe_postgres; do
    docker inspect "$n" >/dev/null || { echo "BLOCKED: missing container $n"; exit 13; }
  done
  docker version >/dev/null
  echo "REMOTE_STOREFRONT_PREFLIGHT_OK"
'

# The operator workstation has previously been unable to reach github.com:443.
# Update only the VPS bare Git mirror; never the live Git checkout.
refresh_mirror_head() {
  "${SSH[@]}" bash -s -- "$SHA" <<'REMOTE_MIRROR'
set -euo pipefail
SHA="$1"
MIRROR='/opt/karzar/mirror/Karzar.git'
[[ -d "$MIRROR/objects" ]] || { echo 'BLOCKED_NO_VPS_MIRROR' >&2; exit 30; }
timeout 90s git -C "$MIRROR" fetch origin '+refs/heads/main:refs/heads/main'
actual="$(git -C "$MIRROR" rev-parse refs/heads/main)"
[[ "$actual" == "$SHA" ]] || {
  echo "BLOCKED_VPS_MAIN_DRIFT=$actual expected=$SHA" >&2
  exit 31
}
echo "VPS_MIRROR_MAIN_VERIFIED=$SHA"
REMOTE_MIRROR
}
refresh_mirror_head

MIRROR_URL="ssh://${DEPLOY_SSH_USER}@${HOST_ALIAS}/opt/karzar/mirror/Karzar.git"
fetch_exact_main() {
  GIT_SSH_COMMAND='ssh -o BatchMode=yes -o StrictHostKeyChecking=yes -o ConnectTimeout=8' \
    git -C "$ROOT" fetch --no-tags "$MIRROR_URL" \
      '+refs/heads/main:refs/remotes/origin/main'
  [[ "$(git -C "$ROOT" rev-parse origin/main)" == "$SHA" ]] || {
    echo "BLOCKED: origin/main changed; requested release SHA=$SHA" >&2
    git -C "$ROOT" rev-parse origin/main
    exit 6
  }
}
fetch_exact_main

git cat-file -e "${HOTFIX_SHA}^{commit}"
git merge-base --is-ancestor "$HOTFIX_SHA" "$SHA" || {
  echo 'BLOCKED: required checkout hotfix not in release' >&2; exit 6;
}
git cat-file -e "${FEATURE_SHA}^{commit}"
git merge-base --is-ancestor "$FEATURE_SHA" "$SHA" || {
  echo 'BLOCKED: PR597 tested feature head is missing from merged main' >&2; exit 6;
}
echo "RELEASE_IDENTITY_OK sha=$SHA feature=$FEATURE_SHA"

OUT="$(mktemp -d "${HOME}/Downloads/KARZAR_PR597_RELEASE_XXXXXXXX")"
RELROOT="$(mktemp -d /tmp/karzar-pr597-source-XXXXXXXX)"
REL="$RELROOT/source"
REMOTE_TMP=''
cleanup() {
  local code=$?
  trap - EXIT
  if [[ -d "$REL" ]]; then
    git -C "$ROOT" worktree remove --force "$REL" >/dev/null 2>&1 || true
  fi
  rm -rf -- "$RELROOT"
  if [[ "$code" != 0 ]]; then
    echo "DEPLOY_OR_VALIDATE_STOPPED rc=$code" >&2
    echo "Local evidence retained: $OUT" >&2
    [[ -z "$REMOTE_TMP" ]] || echo "Remote staging retained: $REMOTE_TMP" >&2
  fi
}
trap cleanup EXIT

echo "EVIDENCE_DIR=$OUT"

# Build from EXACT immutable merged main commit, not the old feature branch.
git worktree add --detach "$REL" "$SHA"
cd "$REL/frontend/Storefront"

echo '=== Checkout/presentation regression tests (official release gate) ==='
npm ci --prefer-offline --no-audit --no-fund
npx vitest run \
  src/lib/attribution/__tests__/checkout-payload.test.ts \
  src/lib/__tests__/product-image-presentation.test.ts \
  src/components/product/__tests__/product-card-image-presentation.test.tsx \
  src/config/__tests__/buyer-navigation.test.ts \
  src/config/__tests__/hero-orb-buyer-destinations.test.ts \
  src/lib/__tests__/mock-category-tree-counts.test.ts
npm run typecheck
npx eslint \
  src/components/layout/site-header.tsx \
  src/components/layout/mega-menu.tsx \
  src/components/catalog/root-category-carousel.tsx \
  src/config/hero-orbs.ts \
  src/lib/mock-api.ts \
  src/lib/crawl-hygiene.ts

# Verify the exact owner-approved seven-group navigation plan on the merged tree.
node --input-type=module - <<'NODE'
import fs from 'node:fs';
const plan = JSON.parse(fs.readFileSync('src/config/phase1-buyer-navigation.json', 'utf8'));
const expected = [
  'KZ.CAT.BUYER_METROLOGY', 'KZ.CAT.BUYER_CUTTING_TOOLS',
  'KZ.CAT.BUYER_WORKHOLDING', 'KZ.CAT.BUYER_TOOLHOLDING',
  'KZ.CAT.BUYER_THREAD_REPAIR', 'KZ.CAT.BUYER_MACHINES',
  'KZ.CAT.BUYER_FLUIDS',
];
if (JSON.stringify(plan.buyer_group_order) !== JSON.stringify(expected)) throw Error('Owner buyer order drift');
const real = plan.groups_and_links.filter(row => row.kind === 'EXISTING_CATEGORY_LINK').map(row => row.source_category_id);
if (real.length !== 109 || new Set(real).size !== 109 || plan.legacy_access.length !== 9) throw Error('Taxonomy identity/legacy coverage drift');
console.log('PR597_NAV_STRUCTURE_PASS real_categories=109 deferred_legacy=9');
NODE

# Retain the reviewed category-icons Docker permission fix from PR #596.
grep -Fq 'COPY --from=builder --chown=nextjs:nodejs /app/public ./public' \
  "$REL/deploy/staging/frontend/Dockerfile.storefront" || {
  echo 'BLOCKED: reviewed public folder ownership fix missing' >&2
  exit 22
}

echo '=== Build production Docker image ==='
cd "$REL"
export GITHUB_SHA="$SHA"
export IMAGE_SOURCE='https://github.com/Shebahati/Karzar'
export NEXT_PUBLIC_USE_MOCK=false
export NEXT_PUBLIC_API_BASE_URL='https://api.karzartools.com/api/v1'
export NEXT_PUBLIC_SITE_URL='https://www.karzartools.com'
export NEXT_PUBLIC_SEO_INDEXABLE=true
export NEXT_PUBLIC_GA_MEASUREMENT_ID='G-NT8ZT3G6HC'
export NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION=false
unset KARZAR_SKIP_DOCKER_BUILD KARZAR_SKIP_CHECKOUT_BAKE_VERIFY KARZAR_SKIP_DOCKER_LOAD || true
bash deploy/staging/scripts/build-storefront-production-image.sh 2>&1 | tee "$OUT/build-image.log"

# Check the exact release image as the unprivileged runtime user, not root.
SHOP_TAG="karzar-shop:sha-$SHA"
docker run --rm --network none --read-only --user 1001:1001 \
  --entrypoint sh "$SHOP_TAG" -c '
    test -r /app/public/category-icons && test -x /app/public/category-icons &&
    ls /app/public/category-icons >/dev/null
  '
echo "CATEGORY_ICONS_ACCESS_PASS sha=$SHA"

# Package using the original repository contract with digest and handoff marker.
export KARZAR_SKIP_DOCKER_BUILD=1
export OUT_DIR="$OUT"
bash deploy/staging/scripts/package-storefront-production-image.sh 2>&1 | tee "$OUT/package.log"
unset KARZAR_SKIP_DOCKER_BUILD
(cd "$OUT" && sha256sum -c storefront-only-image.sha256)

# A newer main commit during build must not silently change the release contract.
refresh_mirror_head
fetch_exact_main

echo '=== Stage release artifact on VPS ==='
LOCAL_TAR_KB="$(du -k "$OUT/storefront-only-image.tar" | awk '{print $1}')"
REMOTE_TMP_FREE_KB="$("${SSH[@]}" 'df -Pk /tmp' | awk 'NR==2 {print $4}')"
if [[ ! "$REMOTE_TMP_FREE_KB" =~ ^[0-9]+$ ]] || (( REMOTE_TMP_FREE_KB < LOCAL_TAR_KB + 262144 )); then
  echo "BLOCKED: remote /tmp staging too small (available_kb=$REMOTE_TMP_FREE_KB, image_kb=$LOCAL_TAR_KB)" >&2
  exit 21
fi
REMOTE_TMP="$("${SSH[@]}" 'mktemp -d /tmp/karzar-sf-pr597-XXXXXXXX')"
[[ "$REMOTE_TMP" == /tmp/karzar-sf-pr597-* ]] || { echo 'BLOCKED: invalid remote staging path' >&2; exit 14; }
"${SSH[@]}" "mkdir -m 700 '${REMOTE_TMP}/artifact'"
tar -czf "$OUT/release-scripts.tar.gz" -C "$REL" deploy/staging/scripts
"${SCP[@]}" \
  "$OUT/storefront-only-image.tar" \
  "$OUT/storefront-only-image.sha256" \
  "$OUT/STOREFRONT_ONLY_HANDOFF_COMPLETE" \
  "${SCP_TARGET}:${REMOTE_TMP}/artifact/"
"${SCP[@]}" "$OUT/release-scripts.tar.gz" "${SCP_TARGET}:${REMOTE_TMP}/"
"${SSH[@]}" "tar -xzf '${REMOTE_TMP}/release-scripts.tar.gz' -C '${REMOTE_TMP}'"

# Explicit two-stage, fail-closed built-in deployment contract.
run_remote() {
  local stage="$1"
  "${SSH[@]}" "set -eu
    test \"\$(hostname)\" = srv5944957438
    test \"\$(id -u)\" -ne 0 || { echo BLOCKED_REMOTE_ROOT; exit 11; }
    test \"\${KARZAR_DEPLOY_FREEZE:-false}\" != true
    export GITHUB_SHA='$SHA' EXPECTED_SHA='$SHA' MODE='$stage'
    export ARTIFACT_DIR='${REMOTE_TMP}/artifact'
    bash '${REMOTE_TMP}/deploy/staging/scripts/deploy-storefront-only.sh'
  "
}

echo '=== VPS validate-only: immutable image checks + candidate smoke ==='
run_remote validate-only 2>&1 | tee "$OUT/validate-only.log"
grep -Fq "STOREFRONT_ONLY_VALIDATE_OK sha=$SHA" "$OUT/validate-only.log" || {
  echo 'BLOCKED: candidate validation success marker missing' >&2; exit 15;
}
echo 'STOREFRONT_ONLY_VALIDATE_CONFIRMED'
if [[ "$MODE" == --validate-only ]]; then
  echo "VALIDATE_ONLY_SUCCESS sha=$SHA"
  echo "To switch production after passing this gate, rerun with --deploy."
  exit 0
fi

echo '=== VPS storefront-only production deploy (authorized) ==='
run_remote deploy 2>&1 | tee "$OUT/deploy.log"
if ! grep -Fq "STOREFRONT_ONLY_DEPLOY_OK sha=$SHA" "$OUT/deploy.log" \
  && ! grep -Fq "STOREFRONT_ONLY_ALREADY_DEPLOYED sha=$SHA" "$OUT/deploy.log"; then
  echo 'DEPLOY_NOT_CONFIRMED: check logs for rollback status' >&2
  exit 16
fi

# Read-only post-deploy identity & public smoke. No other service mutation.
"${SSH[@]}" "set -eu
  actual=\$(docker inspect karzar_shop --format '{{ index .Config.Labels \"org.opencontainers.image.revision\" }}')
  test \"\$actual\" = '$SHA' || { echo \"WRONG_REVISION=\$actual\"; exit 17; }
  for url in 'https://www.karzartools.com/' 'https://www.karzartools.com/catalog' 'https://www.karzartools.com/catalog?buyer_group=KZ.CAT.BUYER_METROLOGY' 'https://www.karzartools.com/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&buyer_section=KZ.CAT.CUTTING_FAMILY_INSERTS' 'https://www.karzartools.com/catalog?buyer_group=KZ.CAT.BUYER_CUTTING_TOOLS&buyer_section=KZ.CAT.CUTTING_FAMILY_ENDMILLS'; do
    curl --fail --silent --show-error --location --output /dev/null \"\$url\"
  done
  echo 'POST_DEPLOY_PUBLIC_SMOKE_OK'
" 2>&1 | tee "$OUT/post-deploy.log"

# Keep the verified release handoff in /opt/karzar/incoming, remove only /tmp transfer.
"${SSH[@]}" "case '$REMOTE_TMP' in /tmp/karzar-sf-pr597-*) rm -rf -- '$REMOTE_TMP';; *) exit 99;; esac"
REMOTE_TMP=''
echo "STOREFRONT_ONLY_DEPLOY_CONFIRMED sha=$SHA"
echo "EVIDENCE_DIR=$OUT"