"""Static safety tests for the Storefront-only production deployment workflow."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".github/workflows/deploy-storefront-only.yml"
DEPLOY_SH = ROOT / "deploy/staging/scripts/deploy-storefront-only.sh"
BUILD_SH = ROOT / "deploy/staging/scripts/build-storefront-production-image.sh"
DOCKERFILE = ROOT / "deploy/staging/frontend/Dockerfile.storefront"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_workflow_is_manual_dispatch_only_on_main():
    text = _read(WF)
    assert "workflow_dispatch:" in text
    assert "pull_request:" not in text
    assert "push:" not in text.split("on:")[1].split("jobs:")[0]
    assert "refs/heads/main" in text
    assert "Shebahati/Karzar" in text


def test_workflow_requires_expected_sha_and_deploy_confirmation():
    text = _read(WF)
    assert "expected_sha" in text
    assert "expected_sha must equal the workflow run revision" in text
    assert "deploy-storefront-only" in text
    assert "validate-only" in text


def test_workflow_uses_production_environment_and_shared_concurrency():
    text = _read(WF)
    assert "group: deploy-live" in text
    assert "cancel-in-progress: false" in text
    assert "environment: production" in text
    assert text.index("environment: production") > text.index("if: github.event.inputs.mode == 'deploy'")


def test_workflow_checks_deploy_freeze_twice():
    text = _read(WF)
    assert text.count("KARZAR_DEPLOY_FREEZE") >= 2


def test_workflow_builds_shop_only_and_keeps_checkout_flag_disabled():
    text = _read(WF)
    assert "build-storefront-production-image.sh" in text
    assert "deploy-backend.sh" not in text
    assert "deploy-frontend.sh" not in text
    assert "NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION: \"false\"" in text
    assert "karzar_shop" in text or "deploy-storefront-only.sh" in text


def test_deploy_script_does_not_replace_admin_or_backend():
    text = _read(DEPLOY_SH)
    for forbidden in (
        "deploy-backend.sh",
        "deploy-frontend.sh",
        "deploy-frontend-build-local.sh",
        "docker rm -f karzar_admin",
        "docker rm -f lathe_api",
        "docker compose",
    ):
        assert forbidden not in text
    assert "validate-only" in text
    assert "ROLLBACK_" in text
    assert "MANUAL_RECOVERY_REQUIRED" in text


def test_build_script_sets_checkout_acquisition_false_by_default():
    text = _read(BUILD_SH)
    assert "NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION" in text
    assert "${NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION:-false}" in text


def test_dockerfile_declares_checkout_build_arg():
    text = _read(DOCKERFILE)
    assert "NEXT_PUBLIC_CHECKOUT_SEND_ACQUISITION" in text


def test_production_and_staging_share_deploy_live_concurrency():
    prod = _read(ROOT / ".github/workflows/deploy-production.yml")
    staging = _read(ROOT / ".github/workflows/deploy-staging.yml")
    assert "group: deploy-live" in prod
    assert "group: deploy-live" in staging


def test_smoke_script_uses_api_ready_root_not_api_v1_prefix():
    smoke = _read(ROOT / "deploy/staging/scripts/smoke-storefront-only-deploy.sh")
    assert "API_READY_URL" in smoke
    assert 'check "api_ready" "${API_READY_URL}"' in smoke
    assert "${API_BASE}/ready" not in smoke


def test_workflow_ensures_git_mirror_on_vps():
    text = _read(WF)
    assert text.count("ensure-git-mirror.sh") >= 2


def test_deploy_script_uses_spec_based_live_switch_and_handoff_verification():
    text = _read(DEPLOY_SH)
    assert "karzar_storefront_switch_live_from_spec" in text
    assert "karzar_assert_storefront_only_handoff_marker" in text
    assert "karzar_storefront_copy_artifact_from_dir" in text
    assert 'docker run -d --name "$KARZAR_SHOP_CONTAINER" --restart unless-stopped' not in text
    assert "karzar_assert_running_shop_revision" in text


def test_lib_checkout_verifier_uses_node_module_stdin():
    lib = _read(ROOT / "deploy/staging/scripts/storefront-only-deploy-lib.sh")
    assert "--input-type=module" in lib
    assert "/dev/stdin" not in lib.split("karzar_verify_checkout_acquisition_disabled_in_image")[1].split("}")[0]


def test_workflow_artifact_upload_excludes_vps_state():
    text = _read(WF)
    upload_block = text.split("upload-artifact@v4")[1].split("jobs:")[0] if "upload-artifact@v4" in text else text
    assert "rollback-karzar_shop.json" not in upload_block
    assert "run-spec.json" not in upload_block

