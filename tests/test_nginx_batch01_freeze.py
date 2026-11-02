"""Tests for nginx Batch 01 product-image writer freeze controller."""

from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path

import pytest
from scripts.ops import nginx_batch01_freeze_controller as controller
from scripts.ops import nginx_batch01_freeze_lib as lib

from tests.nginx_batch01_freeze_harness import IsolatedFreezeHarness

pytestmark = pytest.mark.skipif(shutil.which("nginx") is None, reason="nginx binary required")


def test_maps_inactive_flag_is_zero() -> None:
    text = lib.render_maps_conf(generation_id="abc", active=False)
    assert '"1:1"   0' in text


def test_render_active_contains_generation() -> None:
    snippet = lib.render_server_if_snippet(generation_id="gen123", active=True)
    assert "gen123" in snippet
    assert "return 503" in snippet


def test_production_mutation_guard() -> None:
    env = os.environ.copy()
    env.pop(lib.PRODUCTION_MUTATION_ENV, None)
    env.pop(lib.ISOLATED_ROOT_ENV, None)
    with pytest.raises(lib.ControllerError):
        lib.assert_production_mutation_allowed()


class TestIsolatedFreezeHarness:
    def test_activate_verify_deactivate(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            rc = controller.main(
                [
                    "preflight",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc == 0
            rc = controller.main(
                [
                    "activate",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc == 0
            conv = lib.verify_freeze_convergence(
                harness.api_base, generation_id=_last_generation(harness.root)
            )
            assert conv.passed, conv.failures
            sessions = list(layout.sessions_root().iterdir())
            assert len(sessions) == 1
            session_id = sessions[0].name
            rc = controller.main(
                [
                    "deactivate",
                    "--session-id",
                    session_id,
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc == 0
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
        finally:
            harness.stop()

    def test_reload_convergence_new_connections(self, tmp_path: Path) -> None:
        """Reproduce: first probe after reload may hit old worker (401); new connections converge to 503."""
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
            os.environ.update(harness.env())
            ev = lib.create_session_backup(lib.PathLayout(root=harness.root))
            lib.activate_freeze_files(ev)
            assert lib.nginx_test(lib.PathLayout(root=harness.root))[0]
            harness.reload()
            gen = ev.generation_id
            codes = []
            for _ in range(6):
                code, body, _ = lib.http_probe(
                    f"{harness.api_base}/api/v1/products/1044/images",
                    method="POST",
                    body=b"{}",
                )
                codes.append(code)
                if code == 503 and gen.encode() in body:
                    break
                time.sleep(0.2)
            assert 503 in codes, f"expected eventual 503, saw {codes}"
        finally:
            harness.stop()

    def test_watchdog_rollback_after_sigkill(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.FREEZE_ACTIVATING
            ev.armed = True
            ev.save()
            lib.activate_freeze_files(ev)
            harness.reload()
            os.kill(os.getpid(), 0)  # sanity
            # Simulate dead controller mid-activation
            ev.controller_pid = 999999
            ev.state = lib.FreezeState.FREEZE_ACTIVATING
            ev.save()
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
        finally:
            harness.stop()

    def test_rollback_restores_baseline(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            rc = controller.main(
                [
                    "activate",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc == 0
            session_id = next(layout.sessions_root().iterdir()).name
            rc = controller.main(
                [
                    "rollback",
                    "--session-id",
                    session_id,
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc == 0
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
        finally:
            harness.stop()

    def test_route_coverage_frozen(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
            os.environ.update(harness.env())
            ev = lib.create_session_backup(lib.PathLayout(root=harness.root))
            lib.activate_freeze_files(ev)
            harness.reload()
            gen = ev.generation_id
            paths = [
                "/api/v1/products/1044/images",
                "/api/v1/products/1044/images/",
                "/api/v1/products/1044/images/9/primary",
                "/api/v1/products/1044/images/reorder",
            ]
            for path in paths:
                for method in ("POST", "PATCH", "DELETE", "PUT"):
                    code, body, _ = lib.http_probe(
                        f"{harness.api_base}{path}",
                        method=method,
                        body=b"{}" if method in {"POST", "PATCH", "PUT"} else None,
                    )
                    assert code == 503, f"{method} {path} -> {code}"
                    assert gen.encode() in body
            code, body, _ = lib.http_probe(
                f"{harness.api_base}/api/v1/products/1044/images", method="GET"
            )
            assert code == 200
            assert b"upstream" in body
            code, _, _ = lib.http_probe(
                f"{harness.api_base}/api/v1/checkout", method="POST", body=b"{}"
            )
            assert code == 201
        finally:
            harness.stop()


def _last_generation(root: Path) -> str:
    sessions = list((root / "var/lib/karzar/nginx-freeze-sessions").iterdir())
    data = json.loads((sessions[0] / "state.json").read_text(encoding="utf-8"))
    return data["generation_id"]
