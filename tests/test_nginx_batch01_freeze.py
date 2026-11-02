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
            ev.watchdog_mode = lib.WatchdogMode.ACTIVATION
            ev.activation_deadline_monotonic = time.monotonic() + 3600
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


class TestReliabilityHardening:
    def test_watchdog_skips_rollback_while_controller_alive(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.FREEZE_ACTIVATING
            ev.armed = True
            ev.watchdog_mode = lib.WatchdogMode.ACTIVATION
            ev.controller_pid = os.getpid()
            ev.activation_deadline_monotonic = time.monotonic() + 3600
            ev.activation_deadline_unix = time.time() + 3600
            ev.save()
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.FREEZE_ACTIVATING
        finally:
            harness.stop()

    def test_activation_deadline_triggers_rollback(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.FREEZE_ACTIVATING
            ev.armed = True
            ev.watchdog_mode = lib.WatchdogMode.ACTIVATION
            ev.controller_pid = 999999
            ev.activation_deadline_monotonic = time.monotonic() - 1
            ev.activation_deadline_unix = time.time() - 1
            ev.save()
            lib.activate_freeze_files(ev)
            harness.reload()
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_watchdog_readiness_required(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())

            def _fail_ready(*_a: object, **_k: object) -> None:
                raise lib.ControllerError("watchdog readiness handshake failed", exit_code=4)

            monkeypatch.setattr(
                "scripts.ops.nginx_batch01_freeze_controller.lib.wait_for_watchdog_ready",
                _fail_ready,
            )
            rc = controller.main(
                [
                    "activate",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                    "--with-watchdog",
                    "--max-freeze-seconds",
                    "60",
                ]
            )
            assert rc == 4
        finally:
            harness.stop()

    def test_duplicate_rollback_suppressed(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.ROLLBACK_REQUESTED
            ev.armed = True
            ev.save()
            lock_fd = lib.acquire_rollback_lock(ev.session_dir)
            assert lock_fd is not None
            try:
                rc = lib.execute_rollback(ev, api_base=harness.api_base, reason="operator")
                assert rc == 0
                mid = lib.SessionEvidence.load(ev.session_dir, layout)
                assert mid.state == lib.FreezeState.ROLLBACK_REQUESTED
            finally:
                lib.release_rollback_lock(lock_fd)
            rc2 = lib.execute_rollback(ev, api_base=harness.api_base, reason="operator")
            assert rc2 == 0
            final = lib.SessionEvidence.load(ev.session_dir, layout)
            assert final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_one_reload_per_activate(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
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
            layout = lib.PathLayout(root=harness.root)
            ev = lib.SessionEvidence.load(next(layout.sessions_root().iterdir()), layout)
            assert ev.reload_count == 1
            log = (ev.session_dir / "reload.log").read_text(encoding="utf-8")
            assert log.count("mechanism=nginx_signal_reload") == 1
        finally:
            harness.stop()

    def test_symlink_sites_preserved_on_rollback(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path, symlink_site=True)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            before = lib.capture_path_record(layout.sites_karzar())
            assert before["kind"] == "symlink"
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
            after = lib.capture_path_record(layout.sites_karzar())
            assert after == before
        finally:
            harness.stop()

    def test_external_drift_blocks_activate(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.FREEZE_PREPARED
            ev.armed = True
            ev.save()
            layout.server_snippet().write_text("# tampered\n", encoding="utf-8")
            with pytest.raises(lib.ControllerError):
                lib.assert_controller_files_unmodified_since_backup(ev)
        finally:
            harness.stop()

    def test_freeze_lease_expiration_rollback(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout, max_freeze_seconds=30)
            lib.activate_freeze_files(ev)
            harness.reload()
            ev.state = lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            ev.armed = True
            ev.watchdog_mode = lib.WatchdogMode.LEASE
            ev.freeze_lease_until_monotonic = time.monotonic() - 1
            ev.freeze_lease_until_unix = time.time() - 1
            ev.save()
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
            audit = (ev.session_dir / "lease_audit.jsonl").read_text(encoding="utf-8")
            assert "lease_expired" in audit
        finally:
            harness.stop()

    def test_session_reload_after_simulated_reboot(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout, max_freeze_seconds=10)
            lib.activate_freeze_files(ev)
            harness.reload()
            ev.state = lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            ev.armed = True
            ev.watchdog_mode = lib.WatchdogMode.LEASE
            # Simulated reboot: monotonic clock reset; wall-clock lease still expired.
            ev.freeze_lease_until_monotonic = time.monotonic() + 3600
            ev.freeze_lease_until_unix = time.time() - 1
            ev.save()
            ev2 = lib.SessionEvidence.load(ev.session_dir, layout)
            rc = lib.run_watchdog_once(ev2.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_rollback_in_progress_not_reentrant(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            ev.state = lib.FreezeState.ROLLBACK_IN_PROGRESS
            ev.armed = True
            ev.save()
            lock_fd = lib.acquire_rollback_lock(ev.session_dir)
            assert lock_fd is not None
            try:
                should, why = lib.watchdog_should_rollback(ev)
                assert not should
                assert "rollback_active" in why
            finally:
                lib.release_rollback_lock(lock_fd)
            should, why = lib.watchdog_should_rollback(ev)
            assert should
            assert "rollback_abandoned" in why
        finally:
            harness.stop()


class TestFinalSafetyGate:
    def test_abandoned_rollback_recovered_by_watchdog(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            lib.activate_freeze_files(ev)
            harness.reload()
            ev.state = lib.FreezeState.ROLLBACK_IN_PROGRESS
            ev.armed = True
            ev.save()
            assert lib.rollback_lock_unowned(ev.session_dir)
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
        finally:
            harness.stop()

    @pytest.mark.parametrize("abort_phase", ("after_restore", "before_reload"))
    def test_sigkill_during_rollback_resumes(
        self, tmp_path: Path, abort_phase: str
    ) -> None:
        import subprocess
        import sys

        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout)
            lib.activate_freeze_files(ev)
            harness.reload()
            ev.state = lib.FreezeState.ROLLBACK_REQUESTED
            ev.armed = True
            ev.save()
            env = os.environ.copy()
            env.update(harness.env())
            env["KARZAR_FREEZE_TEST_ROLLBACK_ABORT"] = abort_phase
            env["SESSION_DIR"] = str(ev.session_dir)
            env["API_BASE"] = harness.api_base
            worker = (
                "from pathlib import Path\n"
                "import os\n"
                "from scripts.ops import nginx_batch01_freeze_lib as lib\n"
                "layout = lib.layout_from_env()\n"
                "session = Path(os.environ['SESSION_DIR'])\n"
                "ev = lib.SessionEvidence.load(session, layout)\n"
                "lib.execute_rollback(ev, api_base=os.environ['API_BASE'], reason='operator')\n"
            )
            proc = subprocess.Popen(
                [sys.executable, "-c", worker],
                env=env,
                cwd=str(Path(__file__).resolve().parents[1]),
            )
            proc.wait(timeout=30)
            assert proc.returncode != 0
            stuck = lib.SessionEvidence.load(ev.session_dir, layout)
            assert stuck.state == lib.FreezeState.ROLLBACK_IN_PROGRESS
            assert lib.rollback_lock_unowned(ev.session_dir)
            rc = lib.run_watchdog_once(ev.session_dir, api_base=harness.api_base)
            assert rc == 0
            final = lib.SessionEvidence.load(ev.session_dir, layout)
            assert final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_isolated_root_rejects_production_overlap(self, tmp_path: Path) -> None:
        with pytest.raises(lib.ControllerError, match="refusing isolated root /"):
            lib.validate_isolated_root(Path("/"))
        link = tmp_path / "evil"
        link.symlink_to("/etc/nginx")
        with pytest.raises(lib.ControllerError, match="contains production path"):
            lib.validate_isolated_root(link)

    def test_activate_rejects_unauthorized_production_paths(self, tmp_path: Path) -> None:
        os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
        os.environ.pop(lib.PRODUCTION_MUTATION_ENV, None)
        with pytest.raises(lib.ControllerError):
            lib.assert_production_mutation_allowed()
        os.environ.pop(lib.ISOLATED_ROOT_ENV, None)
        with pytest.raises(lib.ControllerError):
            controller.main(
                [
                    "activate",
                    "--isolated-root",
                    "/",
                    "--api-base",
                    "http://127.0.0.1:1",
                ]
            )

    def test_preflight_fails_when_api_checks_fail(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            rc = controller.main(
                [
                    "preflight",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    "http://127.0.0.1:1",
                ]
            )
            assert rc == 1
        finally:
            harness.stop()

    def test_post_reboot_recovery_simulated(self, tmp_path: Path) -> None:
        """Simulated reboot: no systemd; scan discovers expired armed session."""
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            layout = lib.PathLayout(root=harness.root)
            ev = lib.create_session_backup(layout, max_freeze_seconds=60)
            lib.activate_freeze_files(ev)
            harness.reload()
            ev.state = lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            ev.armed = True
            ev.watchdog_mode = lib.WatchdogMode.LEASE
            ev.freeze_lease_until_unix = time.time() - 1
            ev.freeze_lease_until_monotonic = time.monotonic() + 3600
            ev.save()
            rc = lib.run_post_reboot_recovery(layout, api_base=harness.api_base)
            assert rc == 0
            reloaded = lib.SessionEvidence.load(ev.session_dir, layout)
            assert reloaded.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_max_freeze_seconds_validation(self) -> None:
        with pytest.raises(lib.ControllerError):
            lib.validate_max_freeze_seconds(0)
        with pytest.raises(lib.ControllerError):
            lib.validate_max_freeze_seconds(lib.MAX_FREEZE_SECONDS + 1)


class TestDeactivationAndRebootSupervision:
    @pytest.mark.parametrize("abort_phase", ("after_files", "before_verify"))
    def test_sigkill_during_deactivate_resumes(
        self, tmp_path: Path, abort_phase: str
    ) -> None:
        import subprocess
        import sys

        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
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
            session_dir = layout.sessions_root() / session_id
            env = os.environ.copy()
            env.update(harness.env())
            env["KARZAR_FREEZE_TEST_DEACTIVATE_ABORT"] = abort_phase
            env["SESSION_DIR"] = str(session_dir)
            env["API_BASE"] = harness.api_base
            worker = (
                "from pathlib import Path\n"
                "import os\n"
                "from scripts.ops import nginx_batch01_freeze_lib as lib\n"
                "layout = lib.layout_from_env()\n"
                "session = Path(os.environ['SESSION_DIR'])\n"
                "ev = lib.SessionEvidence.load(session, layout)\n"
                "lib.execute_deactivation(ev, api_base=os.environ['API_BASE'], reason='operator')\n"
            )
            proc = subprocess.Popen(
                [sys.executable, "-c", worker],
                env=env,
                cwd=str(Path(__file__).resolve().parents[1]),
            )
            proc.wait(timeout=30)
            assert proc.returncode != 0
            stuck = lib.SessionEvidence.load(session_dir, layout)
            assert stuck.state == lib.FreezeState.DEACTIVATING
            assert stuck.armed is True
            assert lib.rollback_lock_unowned(session_dir)
            rc = lib.run_watchdog_once(session_dir, api_base=harness.api_base)
            assert rc == 0
            final = lib.SessionEvidence.load(session_dir, layout)
            assert final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
            assert final.armed is False
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
        finally:
            harness.stop()

    def test_unexpired_freeze_reattached_then_expires_after_simulated_reboot(
        self, tmp_path: Path
    ) -> None:
        """Lease NOT expired at boot scan; supervision reattached; later expiry rolls back."""
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
            os.environ.update(harness.env())
            os.environ["KARZAR_FREEZE_SKIP_SYSTEMCTL"] = "1"
            layout = lib.PathLayout(root=harness.root)
            rc = controller.main(
                [
                    "activate",
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                    "--max-freeze-seconds",
                    "120",
                ]
            )
            assert rc == 0
            session_dir = next(layout.sessions_root().iterdir())
            ev = lib.SessionEvidence.load(session_dir, layout)
            assert ev.state == lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            ev.freeze_lease_until_unix = time.time() + 6
            ev.freeze_lease_until_monotonic = time.monotonic() + 6
            ev.watchdog_pid = None
            ev.save()
            rc = lib.run_post_reboot_recovery(layout, api_base=harness.api_base)
            assert rc == 0
            mid = lib.SessionEvidence.load(session_dir, layout)
            assert mid.state == lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            assert mid.armed is True
            audit = (session_dir / "lease_audit.jsonl").read_text(encoding="utf-8")
            assert "supervision_reattached" in audit
            assert mid.watchdog_pid and lib.pid_alive(mid.watchdog_pid)
            deadline = time.time() + 12
            final = mid
            while time.time() < deadline:
                final = lib.SessionEvidence.load(session_dir, layout)
                if final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED:
                    break
                time.sleep(0.5)
            assert final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
            assert final.armed is False
            ok, _ = lib.verify_anonymous_post_baseline(harness.api_base)
            assert ok
            if mid.watchdog_pid:
                try:
                    os.kill(mid.watchdog_pid, 9)
                except OSError:
                    pass
        finally:
            harness.stop()


class TestSystemdAndLockGate:
    def test_deactivate_lock_before_deactivating_state(self, tmp_path: Path) -> None:
        harness = IsolatedFreezeHarness(tmp_path)
        harness.start()
        try:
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
            session_dir = next(layout.sessions_root().iterdir())
            ev = lib.SessionEvidence.load(session_dir, layout)
            assert ev.state == lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            lock_fd = lib.acquire_rollback_lock(session_dir)
            assert lock_fd is not None
            try:
                rc = controller.main(
                    [
                        "deactivate",
                        "--session-id",
                        session_dir.name,
                        "--isolated-root",
                        str(harness.root),
                        "--api-base",
                        harness.api_base,
                    ]
                )
                assert rc == lib.DEACTIVATE_IN_PROGRESS_EXIT
                mid = lib.SessionEvidence.load(session_dir, layout)
                assert mid.state == lib.FreezeState.FREEZE_ACTIVE_VERIFIED
            finally:
                lib.release_rollback_lock(lock_fd)
            rc2 = controller.main(
                [
                    "deactivate",
                    "--session-id",
                    session_dir.name,
                    "--isolated-root",
                    str(harness.root),
                    "--api-base",
                    harness.api_base,
                ]
            )
            assert rc2 == 0
            final = lib.SessionEvidence.load(session_dir, layout)
            assert final.state == lib.FreezeState.BASELINE_RESTORED_VERIFIED
        finally:
            harness.stop()

    def test_systemd_start_failure_not_logged_as_reattached(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import subprocess

        session_dir = tmp_path / "20260101_testsess"
        session_dir.mkdir()
        monkeypatch.delenv(lib.ISOLATED_ROOT_ENV, raising=False)
        monkeypatch.delenv("KARZAR_FREEZE_SKIP_SYSTEMCTL", raising=False)

        real_run = subprocess.run

        def fake_run(cmd: list[str], *args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
            if len(cmd) >= 2 and cmd[0] == "systemctl" and cmd[1] == "start":
                return subprocess.CompletedProcess(cmd, 1, "", "Unit failed")
            return real_run(cmd, *args, **kwargs)

        monkeypatch.setattr(subprocess, "run", fake_run)
        result = lib.ensure_production_systemd_watchdog("testsess", session_dir)
        assert not result.ok
        assert (session_dir / "supervision_systemctl_start.log").exists()

        harness = IsolatedFreezeHarness(tmp_path / "harness")
        harness.start()
        try:
            os.environ.update(harness.env())
            os.environ.pop("KARZAR_FREEZE_SKIP_SYSTEMCTL", None)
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
            session_dir2 = next(layout.sessions_root().iterdir())
            ev = lib.SessionEvidence.load(session_dir2, layout)
            ev.paths = lib.PathLayout()
            rc_reattach = lib.reattach_session_supervision(ev, api_base=harness.api_base)
            assert rc_reattach == lib.SUPERVISION_REATTACH_FAILED_EXIT
            audit = (session_dir2 / "lease_audit.jsonl").read_text(encoding="utf-8")
            assert "supervision_reattach_failed" in audit
            assert (session_dir2 / "supervision_failed.log").exists()
        finally:
            harness.stop()

    def test_systemd_unit_templates_verify_with_systemd_analyze(self, tmp_path: Path) -> None:
        import subprocess

        if shutil.which("systemd-analyze") is None:
            pytest.skip("systemd-analyze not available")
        repo = Path(__file__).resolve().parents[1]
        templates = (
            "karzar-nginx-freeze-watchdog.service.template",
            "karzar-nginx-freeze-boot-recovery.service.template",
        )
        for name in templates:
            raw = (repo / "deploy/staging/systemd" / name).read_text(encoding="utf-8")
            rendered = raw.replace("/opt/karzar/Karzar", str(repo)).replace("%i", "testsess")
            unit_path = tmp_path / name.replace(".template", "")
            unit_path.write_text(rendered, encoding="utf-8")
            proc = subprocess.run(
                ["systemd-analyze", "verify", str(unit_path)],
                capture_output=True,
                text=True,
            )
            assert proc.returncode == 0, proc.stderr or proc.stdout
