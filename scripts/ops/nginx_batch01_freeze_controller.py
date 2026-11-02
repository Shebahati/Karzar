#!/usr/bin/env python3
"""Karzar Batch 01 Nginx product-image writer freeze controller."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from scripts.ops import nginx_batch01_freeze_lib as lib


def _layout(args: argparse.Namespace) -> lib.PathLayout:
    if args.isolated_root:
        root = lib.validate_isolated_root(args.isolated_root)
        os.environ[lib.ISOLATED_ROOT_ENV] = str(root)
    elif os.environ.get(lib.ISOLATED_ROOT_ENV):
        lib.validate_isolated_root(Path(os.environ[lib.ISOLATED_ROOT_ENV]))
    return lib.layout_from_env()


def cmd_preflight(args: argparse.Namespace) -> int:
    layout = _layout(args)
    issues = lib.collision_preflight(layout)
    ok_t, out_t = lib.nginx_test(layout)
    print(f"state={lib.FreezeState.BASELINE_VERIFIED.value if ok_t and not issues else 'PREFLIGHT_FAILED'}")
    print(f"nginx_test={'ok' if ok_t else 'fail'}")
    if not ok_t:
        print(out_t)
    for issue in issues:
        print(f"issue={issue}")
    api_ok = True
    if args.api_base:
        ok, detail = lib.verify_ready(args.api_base)
        print(f"ready={'ok' if ok else 'fail'} {detail}")
        ok_b, detail_b = lib.verify_anonymous_post_baseline(args.api_base)
        print(f"anonymous_post_baseline={'ok' if ok_b else 'fail'} {detail_b}")
        api_ok = ok and ok_b
    return 0 if ok_t and not issues and api_ok else 1


def cmd_status(args: argparse.Namespace) -> int:
    layout = _layout(args)
    session_dir = layout.sessions_root() / args.session_id
    if not session_dir.exists():
        print("state=UNKNOWN session_missing")
        return 1
    ev = lib.SessionEvidence.load(session_dir, layout)
    print(
        json.dumps(
            {
                "session_id": ev.session_id,
                "generation_id": ev.generation_id,
                "state": ev.state.value,
                "armed": ev.armed,
                "watchdog_mode": ev.watchdog_mode.value if ev.watchdog_mode else None,
                "controller_pid": ev.controller_pid,
                "watchdog_pid": ev.watchdog_pid,
                "reload_count": ev.reload_count,
                "freeze_lease_until_monotonic": ev.freeze_lease_until_monotonic,
                "freeze_lease_until_unix": ev.freeze_lease_until_unix,
            },
            indent=2,
        )
    )
    return 0


def _start_watchdog(session_dir: Path, api_base: str | None) -> int:
    env = os.environ.copy()
    script = Path(__file__).resolve().parent / "nginx_batch01_freeze_watchdog.py"
    proc = subprocess.Popen(
        [
            sys.executable,
            str(script),
            "--session-dir",
            str(session_dir),
            "--loop",
            "--interval",
            "1",
        ]
        + (["--api-base", api_base] if api_base else []),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    return proc.pid


def cmd_activate(args: argparse.Namespace) -> int:
    if not args.isolated_root:
        lib.assert_production_mutation_allowed()
        if not args.with_watchdog:
            raise lib.ControllerError(
                "production activation requires --with-watchdog "
                "(readiness handshake before nginx mutation)",
                exit_code=2,
            )
    layout = _layout(args)
    api_base = args.api_base
    if not api_base:
        raise SystemExit("--api-base required for activation verification")
    lib.validate_max_freeze_seconds(args.max_freeze_seconds)

    issues = lib.collision_preflight(layout)
    if issues:
        print("\n".join(f"issue={i}" for i in issues))
        return 2

    ev = lib.create_session_backup(layout, max_freeze_seconds=args.max_freeze_seconds)
    ev.state = lib.FreezeState.FREEZE_PREPARED
    ev.armed = True
    ev.watchdog_mode = lib.WatchdogMode.ACTIVATION
    ev.activation_deadline_monotonic = time.monotonic() + lib.DEFAULT_ACTIVATION_LEASE_SECONDS
    ev.activation_deadline_unix = time.time() + lib.DEFAULT_ACTIVATION_LEASE_SECONDS
    ev.touch_heartbeat()
    ev.save()

    try:
        if args.with_watchdog:
            ev.watchdog_pid = _start_watchdog(ev.session_dir, api_base)
            ev.save()
            lib.wait_for_watchdog_ready(ev.session_dir, expected_pid=ev.watchdog_pid)

        ev.state = lib.FreezeState.FREEZE_ACTIVATING
        ev.touch_heartbeat()
        ev.save()
        lib.assert_controller_files_unmodified_since_backup(ev)
        lib.assert_sites_layout_unchanged(ev)
        lib.activate_freeze_files(ev)
        ok, out = lib.nginx_test(layout)
        if not ok:
            ev.state = lib.FreezeState.FREEZE_VERIFICATION_FAILED
            ev.save()
            (ev.session_dir / "nginx_test_failed.log").write_text(out, encoding="utf-8")
            raise lib.ControllerError("nginx -t failed after freeze install")
        reload = lib.nginx_reload(layout)
        lib.record_reload(ev, reload)
        ev.save()
        if not reload.ok:
            ev.state = lib.FreezeState.FREEZE_VERIFICATION_FAILED
            ev.save()
            (ev.session_dir / "reload_failed.log").write_text(reload.output, encoding="utf-8")
            raise lib.ControllerError(f"nginx reload failed: {reload.output}")
        time.sleep(0.4)

        conv = lib.verify_freeze_convergence(api_base, generation_id=ev.generation_id)
        (ev.session_dir / "activate_convergence.json").write_text(
            json.dumps(
                {
                    "passed": conv.passed,
                    "successes": conv.successes,
                    "attempts": conv.attempts,
                    "failures": conv.failures,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        if not conv.passed:
            ev.state = lib.FreezeState.FREEZE_VERIFICATION_FAILED
            ev.save()
            raise lib.ControllerError("freeze verification failed (convergence)")

        ev.state = lib.FreezeState.FREEZE_ACTIVE_VERIFIED
        ev.armed = True
        ev.watchdog_mode = lib.WatchdogMode.LEASE
        ev.freeze_lease_until_monotonic = time.monotonic() + ev.max_freeze_seconds
        ev.freeze_lease_until_unix = time.time() + ev.max_freeze_seconds
        ev.append_lease_audit(
            "freeze_active",
            lease_seconds=ev.max_freeze_seconds,
            until_monotonic=ev.freeze_lease_until_monotonic,
            until_unix=ev.freeze_lease_until_unix,
        )
        ev.touch_heartbeat()
        ev.save()
        print(f"state={ev.state.value}")
        print(f"session_id={ev.session_id}")
        print(f"generation_id={ev.generation_id}")
        print(f"reload_count={ev.reload_count}")
        return 0
    except lib.ControllerError as exc:
        ev = lib.SessionEvidence.load(ev.session_dir, layout)
        ev.state = lib.FreezeState.ROLLBACK_REQUESTED
        ev.save()
        rc = lib.execute_rollback(ev, api_base=api_base, reason="operator")
        print(f"rollback_rc={rc} error={exc}", file=sys.stderr)
        return exc.exit_code
    except Exception as exc:
        ev = lib.SessionEvidence.load(ev.session_dir, layout)
        ev.state = lib.FreezeState.ROLLBACK_REQUESTED
        ev.save()
        rc = lib.execute_rollback(ev, api_base=api_base, reason=f"unexpected:{type(exc).__name__}")
        print(f"rollback_rc={rc} unexpected={exc}", file=sys.stderr)
        return 1


def cmd_deactivate(args: argparse.Namespace) -> int:
    if not args.isolated_root:
        lib.assert_production_mutation_allowed()
    layout = _layout(args)
    api_base = args.api_base
    session_dir = layout.sessions_root() / args.session_id
    ev = lib.SessionEvidence.load(session_dir, layout)
    lock_fd = lib.acquire_rollback_lock(session_dir)
    if lock_fd is None:
        print("rollback_lock_busy")
        return 6
    try:
        ev = lib.SessionEvidence.load(session_dir, layout)
        ev.armed = False
        ev.append_lease_audit("deactivate_requested")
        ev.save()
        lib.deactivate_freeze_files(ev)
        ok, out = lib.nginx_test(layout)
        if not ok:
            print(out)
            return 3
        reload = lib.nginx_reload(layout)
        lib.record_reload(ev, reload)
        ev.save()
        if not reload.ok:
            print(reload.output)
            return 4
        time.sleep(0.4)
        if api_base:
            conv = lib.verify_baseline_convergence(api_base)
            if not conv.passed:
                print(json.dumps({"failures": conv.failures, "successes": conv.successes}, indent=2))
                return 5
        ev.watchdog_mode = None
        ev.state = lib.FreezeState.BASELINE_RESTORED_VERIFIED
        ev.append_lease_audit("deactivate_complete")
        ev.save()
        lib.stop_watchdog_process(ev)
        print(f"state={ev.state.value}")
        print(f"reload_count={ev.reload_count}")
        return 0
    finally:
        lib.release_rollback_lock(lock_fd)


def cmd_rollback(args: argparse.Namespace) -> int:
    if not args.isolated_root:
        lib.assert_production_mutation_allowed()
    layout = _layout(args)
    session_dir = layout.sessions_root() / args.session_id
    ev = lib.SessionEvidence.load(session_dir, layout)
    ev.state = lib.FreezeState.ROLLBACK_REQUESTED
    ev.save()
    return lib.execute_rollback(ev, api_base=args.api_base, reason="operator")


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--isolated-root",
        type=Path,
        help="Use disposable nginx root (sets KARZAR_NGINX_FREEZE_ISOLATED_ROOT)",
    )
    common.add_argument("--api-base", help="API origin e.g. https://api.karzartools.com")

    parser = argparse.ArgumentParser(
        description="Batch 01 nginx product-image writer freeze controller",
        parents=[common],
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_pre = sub.add_parser("preflight", help="Read-only checks", parents=[common])
    p_pre.set_defaults(func=cmd_preflight)

    p_act = sub.add_parser(
        "activate",
        help="Install freeze + verify (requires auth env on production)",
        parents=[common],
    )
    p_act.add_argument("--with-watchdog", action="store_true")
    p_act.add_argument(
        "--max-freeze-seconds",
        type=int,
        default=lib.DEFAULT_MAX_FREEZE_SECONDS,
        help="Maximum supervised freeze lifetime (default 4h)",
    )
    p_act.set_defaults(func=cmd_activate)

    p_de = sub.add_parser("deactivate", help="Remove freeze + verify baseline", parents=[common])
    p_de.add_argument("--session-id", required=True)
    p_de.set_defaults(func=cmd_deactivate)

    p_rb = sub.add_parser("rollback", help="Restore baseline from session backup", parents=[common])
    p_rb.add_argument("--session-id", required=True)
    p_rb.set_defaults(func=cmd_rollback)

    p_st = sub.add_parser("status", help="Show session state", parents=[common])
    p_st.add_argument("--session-id", required=True)
    p_st.set_defaults(func=cmd_status)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
