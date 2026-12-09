#!/usr/bin/env bash
# Shared helpers for Storefront-only production deploy (karzar_shop). No secrets logged.
set -euo pipefail

if [[ -n "${KARZAR_STOREFRONT_ONLY_LIB_LOADED:-}" ]]; then
  return 0 2>/dev/null || exit 0
fi
KARZAR_STOREFRONT_ONLY_LIB_LOADED=1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=frontend-image-lib.sh
source "${SCRIPT_DIR}/frontend-image-lib.sh"

KARZAR_SHOP_CONTAINER="${KARZAR_SHOP_CONTAINER:-karzar_shop}"
KARZAR_SHOP_PUBLISH="${KARZAR_SHOP_PUBLISH:-127.0.0.1:3000:3000}"
KARZAR_SHOP_CANDIDATE_PUBLISH="${KARZAR_SHOP_CANDIDATE_PUBLISH:-127.0.0.1:3010:3000}"
KARZAR_SHOP_CANDIDATE_NAME="${KARZAR_SHOP_CANDIDATE_NAME:-karzar_shop_candidate}"
KARZAR_CHECKOUT_HOTFIX_SHA="${KARZAR_CHECKOUT_HOTFIX_SHA:-dce2eb8c289a8e7fa8cf0174592377e14780cd5a}"
KARZAR_STOREFRONT_ONLY_BUNDLE="${KARZAR_STOREFRONT_ONLY_BUNDLE:-storefront-only-image.tar}"
KARZAR_STOREFRONT_ONLY_CHECKSUM="${KARZAR_STOREFRONT_ONLY_CHECKSUM:-storefront-only-image.sha256}"
KARZAR_STOREFRONT_ONLY_MARKER="${KARZAR_STOREFRONT_ONLY_MARKER:-STOREFRONT_ONLY_HANDOFF_COMPLETE}"
KARZAR_LIVE_SHOP_BASE="${KARZAR_LIVE_SHOP_BASE:-http://127.0.0.1:3000}"
KARZAR_CANDIDATE_SHOP_BASE="${KARZAR_CANDIDATE_SHOP_BASE:-http://127.0.0.1:3010}"
KARZAR_API_READY_URL="${KARZAR_API_READY_URL:-https://api.karzartools.com/ready}"
KARZAR_PUBLIC_SITE_URL="${KARZAR_PUBLIC_SITE_URL:-https://www.karzartools.com}"
KARZAR_ADMIN_BASE="${KARZAR_ADMIN_BASE:-http://127.0.0.1:3001}"

karzar_git_mirror_path() {
  local root="${KARZAR_ROOT:-/opt/karzar}"
  echo "${KARZAR_GIT_MIRROR:-${KARZAR_MIRROR:-${root}/mirror/Karzar.git}}"
}

karzar_ensure_git_mirror_for_sha() {
  local sha="${1:?sha required}"
  local scripts="${KARZAR_STOREFRONT_SCRIPTS_DIR:-${SCRIPT_DIR}}"
  bash "${scripts}/ensure-git-mirror.sh" "$sha"
}

karzar_storefront_only_incoming_dir() {
  local sha="${1:?sha required}"
  local base="${KARZAR_INCOMING_BASE:-/opt/karzar/incoming}"
  echo "${base}/${sha}/storefront-only"
}

karzar_storefront_only_shop_tag() {
  karzar_frontend_shop_image_tag "$1"
}

karzar_assert_sha40() {
  local sha="$1"
  [[ "$sha" =~ ^[0-9a-f]{40}$ ]] || {
    echo "VERIFY=FAIL invalid sha40" >&2
    return 1
  }
}

karzar_assert_commit_on_main() {
  local sha="$1"
  local mirror
  mirror="$(karzar_git_mirror_path)"
  if [[ ! -d "$mirror" ]]; then
    echo "VERIFY=FAIL git mirror missing at ${mirror}" >&2
    return 1
  fi
  if ! git -C "$mirror" cat-file -e "${sha}^{commit}" 2>/dev/null; then
    echo "VERIFY=FAIL commit not in mirror: ${sha}" >&2
    return 1
  fi
  if ! git -C "$mirror" merge-base --is-ancestor "$sha" refs/heads/main 2>/dev/null \
    && [[ "$(git -C "$mirror" rev-parse refs/heads/main)" != "$sha" ]]; then
    echo "VERIFY=FAIL ${sha} is not reachable from main" >&2
    return 1
  fi
  return 0
}

karzar_assert_checkout_hotfix_in_release() {
  local sha="$1"
  local mirror
  mirror="$(karzar_git_mirror_path)"
  if ! git -C "$mirror" merge-base --is-ancestor "$KARZAR_CHECKOUT_HOTFIX_SHA" "$sha" 2>/dev/null; then
    echo "VERIFY=FAIL release ${sha} does not include checkout hotfix ${KARZAR_CHECKOUT_HOTFIX_SHA}" >&2
    return 1
  fi
}

karzar_running_shop_revision() {
  local image
  image="$(docker inspect "$KARZAR_SHOP_CONTAINER" --format '{{.Config.Image}}' 2>/dev/null || true)"
  [[ -n "$image" ]] || { echo ""; return 0; }
  karzar_docker_image_revision "$image"
}

karzar_assert_running_shop_revision() {
  local expected_sha="$1"
  local running
  running="$(karzar_running_shop_revision)"
  if [[ -z "$running" || "$running" == "<no value>" ]]; then
    echo "VERIFY=FAIL missing running shop ${KARZAR_OCI_REVISION_LABEL}" >&2
    return 1
  fi
  if [[ "$running" != "$expected_sha" ]]; then
    echo "VERIFY=FAIL running shop revision=${running} expected=${expected_sha}" >&2
    return 1
  fi
  return 0
}

karzar_refuse_storefront_downgrade() {
  local expected_sha="$1"
  local running
  running="$(karzar_running_shop_revision)"
  if [[ -z "$running" ]]; then
    return 0
  fi
  if [[ "$running" == "$expected_sha" ]]; then
    return 0
  fi
  local mirror
  mirror="$(karzar_git_mirror_path)"
  if git -C "$mirror" merge-base --is-ancestor "$expected_sha" "$running" 2>/dev/null; then
    echo "VERIFY=FAIL refuse downgrade: running=${running} requested=${expected_sha}" >&2
    return 1
  fi
  if ! git -C "$mirror" merge-base --is-ancestor "$running" "$expected_sha" 2>/dev/null; then
    echo "VERIFY=FAIL running and requested SHAs are not ordered on main (${running} vs ${expected_sha})" >&2
    return 1
  fi
}

karzar_capture_unrelated_container_ids() {
  local names=(lathe_api karzar_admin lathe_postgres lathe_redis)
  local n id
  for n in "${names[@]}"; do
    id="$(docker inspect "$n" --format '{{.Id}}' 2>/dev/null || echo missing)"
    printf '%s=%s\n' "$n" "$id"
  done
}

karzar_assert_unrelated_containers_unchanged() {
  local baseline_file="$1"
  [[ -f "$baseline_file" ]] || {
    echo "VERIFY=FAIL missing baseline ${baseline_file}" >&2
    return 1
  }
  local line name expected actual
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" ]] && continue
    name="${line%%=*}"
    expected="${line#*=}"
    actual="$(docker inspect "$name" --format '{{.Id}}' 2>/dev/null || echo missing)"
    if [[ "$actual" != "$expected" ]]; then
      echo "VERIFY=FAIL unrelated container ${name} changed" >&2
      return 1
    fi
  done < "$baseline_file"
}

karzar_verify_storefront_only_bundle_digest() {
  local dir="${1:?dir required}"
  local bundle="${dir}/${KARZAR_STOREFRONT_ONLY_BUNDLE}"
  local checksum="${dir}/${KARZAR_STOREFRONT_ONLY_CHECKSUM}"
  [[ -f "$bundle" && -f "$checksum" ]] || {
    echo "VERIFY=FAIL missing bundle or checksum" >&2
    return 1
  }
  local file_digest file_name actual_digest
  read -r file_digest file_name < "$checksum"
  [[ "$file_name" == "$KARZAR_STOREFRONT_ONLY_BUNDLE" ]] || {
    echo "VERIFY=FAIL checksum filename mismatch" >&2
    return 1
  }
  actual_digest="$(sha256sum "$bundle" | awk '{print $1}')"
  if [[ "$actual_digest" != "$file_digest" ]]; then
    echo "VERIFY=FAIL bundle digest mismatch" >&2
    return 1
  fi
  echo "$actual_digest"
}

karzar_verify_checkout_acquisition_disabled_in_image() {
  local image_ref="${1:?image ref required}"
  if [[ "${KARZAR_SKIP_CHECKOUT_BAKE_VERIFY:-}" == "1" ]]; then
    return 0
  fi
  local verifier="${SCRIPT_DIR}/verify-storefront-checkout-in-image.mjs"
  [[ -f "$verifier" ]] || {
    echo "VERIFY=FAIL missing ${verifier}" >&2
    return 1
  }
  local out rc
  set +e
  out="$(
    docker run --rm -i --entrypoint node "$image_ref" --input-type=module - \
      < "$verifier" 2>&1
  )"
  rc=$?
  set -e
  if [[ "$rc" != "0" ]]; then
    echo "VERIFY=FAIL checkout verifier exited ${rc} for ${image_ref}" >&2
    return 1
  fi
  if ! grep -q 'VERIFY=OK checkout_acquisition_disabled_in_image' <<<"$out"; then
    echo "VERIFY=FAIL checkout acquisition bake verification failed for ${image_ref}" >&2
    return 1
  fi
}

karzar_storefront_secure_state_dir() {
  local state_dir="${1:?state dir required}"
  mkdir -p "$state_dir"
  chmod 0700 "$state_dir"
}

karzar_storefront_copy_artifact_from_dir() {
  local src="${1:?artifact dir required}"
  local dest="${2:?handoff dir required}"
  local f tmp
  [[ -d "$src" && ! -L "$src" && -d "$dest" && ! -L "$dest" ]] || return 1
  # Validate all inputs before changing any destination.
  for f in "$KARZAR_STOREFRONT_ONLY_BUNDLE" "$KARZAR_STOREFRONT_ONLY_CHECKSUM" "$KARZAR_STOREFRONT_ONLY_MARKER"; do
    [[ -f "${src}/${f}" && ! -L "${src}/${f}" && ! -L "${dest}/${f}" ]] || {
      echo "VERIFY=FAIL missing or symlink artifact file ${f}" >&2
      return 1
    }
    if [[ -e "${dest}/${f}" && ! -f "${dest}/${f}" ]]; then
      echo "VERIFY=FAIL invalid artifact destination ${f}" >&2
      return 1
    fi
  done
  karzar_verify_storefront_only_bundle_digest "$src" >/dev/null || return 1
  for f in "$KARZAR_STOREFRONT_ONLY_BUNDLE" "$KARZAR_STOREFRONT_ONLY_CHECKSUM" "$KARZAR_STOREFRONT_ONLY_MARKER"; do
    if [[ -f "${dest}/${f}" ]] && cmp -s -- "${src}/${f}" "${dest}/${f}"; then
      echo "ARTIFACT_REUSED file=${f}"
      continue
    fi
    tmp="$(mktemp "${dest}/.artifact-copy.XXXXXXXX")" || return 1
    if ! cp -- "${src}/${f}" "$tmp" || ! mv -fT -- "$tmp" "${dest}/${f}"; then
      rm -f -- "$tmp"
      echo "VERIFY=FAIL artifact copy failed for ${f}" >&2
      return 1
    fi
  done
}

# A successful deploy record is separate from the pre-swap handoff marker.
# It is advisory evidence only, not deletion authorization.
karzar_storefront_record_artifact_status() {
  local dir="$1" status="$2" sha="$3" mode="$4"
  local digest="${5:--}" image_id="${6:--}" container_id="${7:--}"
  local tmp timestamp
  [[ -d "$dir" && ! -L "$dir" && "$sha" =~ ^[0-9a-f]{40}$ ]] || return 1
  [[ "$mode" == validate-only || "$mode" == deploy ]] || return 1
  case "$status" in
    attempt_started)
      [[ "$digest" == - && "$image_id" == - && "$container_id" == - ]] || return 1
      ;;
    deploy_success)
      [[ "$mode" == deploy && "$digest" =~ ^[0-9a-f]{64}$ && "$image_id" =~ ^sha256:[0-9a-f]{64}$ && "$container_id" =~ ^[0-9a-f]{64}$ ]] || return 1
      ;;
    *) return 1 ;;
  esac
  [[ ! -L "${dir}/artifact-lifecycle.env" ]] || return 1
  timestamp="$(date -u +%Y-%m-%dT%H:%M:%SZ)" || return 1
  tmp="$(mktemp "${dir}/.artifact-lifecycle.XXXXXXXX")" || return 1
  if ! printf 'status=%s\nsha=%s\nmode=%s\nrecorded_utc=%s\nbundle_sha256=%s\nimage_id=%s\ncontainer_id=%s\n' \
      "$status" "$sha" "$mode" "$timestamp" "$digest" "$image_id" "$container_id" > "$tmp" ||
      ! chmod 0600 "$tmp" || ! mv -fT -- "$tmp" "${dir}/artifact-lifecycle.env"; then
    rm -f -- "$tmp"
    return 1
  fi
}

karzar_assert_storefront_only_handoff_marker() {
  local expected_sha="$1"
  local bundle_digest="$2"
  local handoff_dir="$3"
  local marker="${handoff_dir}/${KARZAR_STOREFRONT_ONLY_MARKER}"
  karzar_read_storefront_only_handoff_marker "$marker" || {
    echo "VERIFY=FAIL unreadable handoff marker" >&2
    return 1
  }
  local expected_tag
  expected_tag="$(karzar_storefront_only_shop_tag "$expected_sha")"
  if [[ "$KARZAR_SF_HANDOFF_SHA" != "$expected_sha" ]]; then
    echo "VERIFY=FAIL handoff marker sha stale or mismatched" >&2
    return 1
  fi
  if [[ "$KARZAR_SF_HANDOFF_BUNDLE_SHA" != "$bundle_digest" ]]; then
    echo "VERIFY=FAIL handoff marker bundle digest stale or mismatched" >&2
    return 1
  fi
  if [[ "$KARZAR_SF_HANDOFF_SHOP" != "$expected_tag" ]]; then
    echo "VERIFY=FAIL handoff marker shop_image stale or mismatched" >&2
    return 1
  fi
}

karzar_reject_foreign_candidate_container() {
  if ! docker inspect "$KARZAR_SHOP_CANDIDATE_NAME" >/dev/null 2>&1; then
    return 0
  fi
  local owner
  owner="$(
    docker inspect "$KARZAR_SHOP_CANDIDATE_NAME" \
      --format '{{ index .Config.Labels "karzar.storefront_only.candidate_owner" }}' 2>/dev/null || true
  )"
  if [[ -z "$owner" ]]; then
    echo "VERIFY=FAIL pre-existing ${KARZAR_SHOP_CANDIDATE_NAME} without storefront-only ownership label" >&2
    return 1
  fi
  if [[ -n "${KARZAR_CANDIDATE_RUN_ID:-}" && "$owner" != "$KARZAR_CANDIDATE_RUN_ID" ]]; then
    echo "VERIFY=FAIL ${KARZAR_SHOP_CANDIDATE_NAME} owned by another run" >&2
    return 1
  fi
}

karzar_cleanup_own_candidate_container() {
  if ! docker inspect "$KARZAR_SHOP_CANDIDATE_NAME" >/dev/null 2>&1; then
    return 0
  fi
  if ! karzar_reject_foreign_candidate_container; then
    return 1
  fi
  docker rm -f "$KARZAR_SHOP_CANDIDATE_NAME" 2>/dev/null || true
}

karzar_run_candidate_smoke() {
  local shop_tag="${1:?shop tag required}"
  export KARZAR_CANDIDATE_RUN_ID="${KARZAR_CANDIDATE_RUN_ID:-${GITHUB_SHA:-local}-${RANDOM}-$$}"
  trap karzar_cleanup_own_candidate_container EXIT
  karzar_reject_foreign_candidate_container || return 1
  karzar_cleanup_own_candidate_container || return 1
  # Candidate must exercise the SAME persistent layout as live, but never write it.
  # Docker --mount fails rather than creating a missing source directory.
  if ! docker run -d --name "$KARZAR_SHOP_CANDIDATE_NAME" \
    --label "karzar.storefront_only.candidate_owner=${KARZAR_CANDIDATE_RUN_ID}" \
    --mount "type=bind,source=/opt/karzar/state/home-layout,target=/app/runtime/home-layout,readonly" \
    -e "HOME_LAYOUT_SHARED_DIR=/app/runtime/home-layout" \
    -p "$KARZAR_SHOP_CANDIDATE_PUBLISH" \
    "$shop_tag"; then
    echo "VERIFY=FAIL candidate container start" >&2
    return 1
  fi
  if ! karzar_run_shop_readiness "$KARZAR_SHOP_CANDIDATE_NAME" "$KARZAR_CANDIDATE_SHOP_BASE" shop_candidate; then
    echo "VERIFY=FAIL candidate readiness" >&2
    return 1
  fi
  if ! karzar_run_shop_smoke candidate "$KARZAR_CANDIDATE_SHOP_BASE"; then
    echo "VERIFY=FAIL candidate smoke" >&2
    return 1
  fi
  trap - EXIT
  karzar_cleanup_own_candidate_container || return 1
  return 0
}

karzar_storefront_switch_live_from_spec() {
  local state_dir="$1"
  local new_image="$2"
  karzar_storefront_verify_rollback_prerequisites "$state_dir" || return 1
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" validate-deploy "${state_dir}/run-spec.json" || return 1
  docker rm -f "$KARZAR_SHOP_CONTAINER" 2>/dev/null || true
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" deploy-new "${state_dir}/run-spec.json" "$new_image"
}

karzar_storefront_capture_run_spec() {
  local container="$1"
  local state_dir="$2"
  karzar_storefront_secure_state_dir "$state_dir"
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" capture \
    "$container" "${state_dir}/run-spec.json" "${state_dir}/rollback-karzar_shop.json"
}

karzar_storefront_verify_rollback_prerequisites() {
  local state_dir="$1"
  if [[ ! -f "${state_dir}/run-spec.json" ]]; then
    echo "VERIFY=FAIL missing run-spec.json for rollback" >&2
    return 1
  fi
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" verify "${state_dir}/run-spec.json"
}

karzar_storefront_restore_run_spec() {
  local state_dir="$1"
  python3 "${SCRIPT_DIR}/storefront_shop_container_spec.py" restore "${state_dir}/run-spec.json"
}

karzar_shop_container_exists() {
  docker inspect "$KARZAR_SHOP_CONTAINER" >/dev/null 2>&1
}

karzar_run_shop_readiness() {
  local container="$1"
  local shop_base="$2"
  local label="$3"
  local wait_script="${KARZAR_WAIT_HTTP_SCRIPT:-${SCRIPT_DIR}/wait-staging-http.sh}"
  WAIT_DOCKER_CONTAINER="$container" \
    bash "$wait_script" "$label" "${shop_base}/" 200
}

karzar_run_shop_smoke() {
  local phase="$1"
  local shop_base="$2"
  SHOP_BASE="$shop_base" \
  API_READY_URL="$KARZAR_API_READY_URL" \
  ADMIN_BASE="$KARZAR_ADMIN_BASE" \
  PUBLIC_SITE="$KARZAR_PUBLIC_SITE_URL" \
    bash "${SCRIPT_DIR}/smoke-storefront-only-deploy.sh" "$phase" || return 1

  # Verify the runtime fetch reads the mounted shared layout, not baked JSON.
  local headers
  headers="$(mktemp)"
  if ! curl --connect-timeout 8 --max-time 25 -fsS -D "$headers" -o /dev/null \
      "${shop_base}/api/storefront/home-layout"; then
    rm -f "$headers"
    echo "VERIFY=FAIL ${phase} shared home-layout GET failed" >&2
    return 1
  fi
  if ! grep -qiF "x-home-layout-source: shared" "$headers"; then
    rm -f "$headers"
    echo "VERIFY=FAIL ${phase} home-layout source not shared" >&2
    return 1
  fi
  rm -f "$headers"
  echo "HOME_LAYOUT_SHARED_SOURCE=PASS phase=${phase}"
}

karzar_write_storefront_only_handoff_marker() {
  local dir="$1"
  local sha="$2"
  local bundle_sha="$3"
  local shop_tag="$4"
  local mode="$5"
  local marker="${dir}/${KARZAR_STOREFRONT_ONLY_MARKER}"
  local tmp="${marker}.tmp.$$"
  umask 077
  cat > "$tmp" <<EOF
sha=${sha}
bundle_sha256=${bundle_sha}
shop_image=${shop_tag}
mode=${mode}
EOF
  chmod 0600 "$tmp"
  mv -f "$tmp" "$marker"
}

karzar_read_storefront_only_handoff_marker() {
  local marker="$1"
  KARZAR_SF_HANDOFF_SHA=""
  KARZAR_SF_HANDOFF_BUNDLE_SHA=""
  KARZAR_SF_HANDOFF_SHOP=""
  KARZAR_SF_HANDOFF_MODE=""
  [[ -f "$marker" ]] || return 1
  local line key val
  while IFS= read -r line || [[ -n "$line" ]]; do
    [[ -z "$line" ]] && continue
    key="${line%%=*}"
    val="${line#*=}"
    case "$key" in
      sha) KARZAR_SF_HANDOFF_SHA="$val" ;;
      bundle_sha256) KARZAR_SF_HANDOFF_BUNDLE_SHA="$val" ;;
      shop_image) KARZAR_SF_HANDOFF_SHOP="$val" ;;
      mode) KARZAR_SF_HANDOFF_MODE="$val" ;;
    esac
  done < "$marker"
  [[ -n "$KARZAR_SF_HANDOFF_SHA" && -n "$KARZAR_SF_HANDOFF_BUNDLE_SHA" ]]
}
