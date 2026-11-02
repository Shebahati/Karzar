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
        os.environ[lib.ISOLATED_ROOT_ENV] = str(args.isolated_root)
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
    if args.api_base:
        ok, detail = lib.verify_ready(args.api_base)
        print(f"ready={'ok' if ok else 'fail'} {detail}")
        ok_b, detail_b = lib.verify_anonymous_post_baseline(args.api_base)
        print(f"anonymous_post_baseline={'ok' if ok_b else 'fail'} {detail_b}")
    return 0 if ok_t and not issues else 1


def cmd_status(args: argparse.Namespace) -> int:
    layout = _layout(args)
    session_dir = layout.sessions_root() / args.session_id
    if not session_dir.exists():
        print("state=UNKNOWN session_missing")
        return 1
    ev = lib.SessionEvidence.load(session_dir, layout)
    print(json.dumps(
        {
            "session_id": ev.session_id,
            "generation_id": ev.generation_id,
            "state": ev.state.value,
            "armed": ev.armed,
            "controller_pid": ev.controller_pid,
            "watchdog_pid": ev.watchdog_pid,
        },
        indent=2,
    ))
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
            "2",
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
    layout = _layout(args)
    api_base = args.api_base
    if not api_base:
        raise SystemExit("--api-base required for activation verification")

    issues = lib.collision_preflight(layout)
    if issues:
        print("\n".join(f"issue={i}" for i in issues))
        return 2

    ev = lib.create_session_backup(layout)
    ev.state = lib.FreezeState.FREEZE_PREPARED
    ev.armed = True
    ev.save()

    if args.with_watchdog:
        ev.watchdog_pid = _start_watchdog(ev.session_dir, api_base)
        ev.save()

    try:
        ev.state = lib.FreezeState.FREEZE_ACTIVATING
        ev.save()
        lib.activate_freeze_files(ev)
        ok, out = lib.nginx_test(layout)
        if not ok:
            ev.state = lib.FreezeState.FREEZE_VERIFICATION_FAILED
            ev.save()
            (ev.session_dir / "nginx_test_failed.log").write_text(out, encoding="utf-8")
            raise lib.ControllerError("nginx -t failed after freeze install")
        ok, out = lib.nginx_reload(layout)
        if not ok:
            ev.state = lib.FreezeState.FREEZE_VERIFICATION_FAILED
            ev.save()
            (ev.session_dir / "reload_failed.log").write_text(out, encoding="utf-8")
            raise lib.ControllerError("nginx reload failed")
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
        ev.armed = False
        ev.save()
        print(f"state={ev.state.value}")
        print(f"session_id={ev.session_id}")
        print(f"generation_id={ev.generation_id}")
        return 0
    except lib.ControllerError as exc:
        ev.state = lib.FreezeState.ROLLBACK_REQUESTED
        ev.save()
        rc = cmd_rollback(
            argparse.Namespace(
                session_id=ev.session_id,
                isolated_root=args.isolated_root,
                api_base=api_base,
            )
        )
        print(f"rollback_rc={rc} error={exc}", file=sys.stderr)
        return exc.exit_code


def cmd_deactivate(args: argparse.Namespace) -> int:
    if not args.isolated_root:
        lib.assert_production_mutation_allowed()
    layout = _layout(args)
    api_base = args.api_base
    session_dir = layout.sessions_root() / args.session_id
    ev = lib.SessionEvidence.load(session_dir, layout)
    lib.deactivate_freeze_files(ev)
    ok, out = lib.nginx_test(layout)
    if not ok:
        print(out)
        return 3
    ok, out = lib.nginx_reload(layout)
    if not ok:
        print(out)
        return 4
    time.sleep(0.4)
    if api_base:
        conv = lib.verify_baseline_convergence(api_base)
        if not conv.passed:
            print(json.dumps({"failures": conv.failures, "successes": conv.successes}, indent=2))
            return 5
    ev.armed = False
    ev.state = lib.FreezeState.BASELINE_RESTORED_VERIFIED
    ev.save()
    print(f"state={ev.state.value}")
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    if not args.isolated_root:
        lib.assert_production_mutation_allowed()
    layout = _layout(args)
    session_dir = layout.sessions_root() / args.session_id
    ev = lib.SessionEvidence.load(session_dir, layout)
    ev.state = lib.FreezeState.ROLLBACK_IN_PROGRESS
    ev.save()
    lib.restore_session_backup(ev)
    lib.deactivate_freeze_files(ev)
    ok, out = lib.nginx_test(layout)
    if not ok:
        ev.state = lib.FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.save()
        print(out)
        return 3
    ok, out = lib.nginx_reload(layout)
    if not ok:
        ev.state = lib.FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.save()
        print(out)
        return 4
    time.sleep(0.4)
    if args.api_base:
        conv = lib.verify_baseline_convergence(args.api_base)
        if not conv.passed:
            ev.state = lib.FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.save()
            print(json.dumps({"failures": conv.failures}, indent=2))
            return 5
    ev.state = lib.FreezeState.BASELINE_RESTORED_VERIFIED
    ev.armed = False
    ev.save()
    print(f"state={ev.state.value}")
    return 0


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
