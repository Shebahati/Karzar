#!/usr/bin/env python3
"""Independent rollback watchdog for nginx Batch 01 freeze sessions."""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path

from scripts.ops import nginx_batch01_freeze_lib as lib


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Karzar nginx freeze watchdog")
    parser.add_argument("--session-dir", type=Path, default=None)
    parser.add_argument("--api-base", default=None)
    parser.add_argument("--loop", action="store_true")
    parser.add_argument("--interval", type=float, default=1.0)
    parser.add_argument("--once", action="store_true", help="Single evaluation (systemd oneshot)")
    parser.add_argument(
        "--recover-all",
        action="store_true",
        help="Post-reboot scan of armed sessions (systemd boot oneshot)",
    )
    args = parser.parse_args(argv)

    if args.recover_all:
        layout = lib.layout_from_env()
        return lib.run_post_reboot_recovery(layout, api_base=args.api_base)

    if not args.session_dir:
        parser.error("--session-dir required unless --recover-all")

    lib.write_watchdog_ready(args.session_dir, pid=os.getpid())

    if args.loop and not args.once:
        while True:
            lib.touch_watchdog_heartbeat(args.session_dir, pid=os.getpid())
            rc = lib.run_watchdog_once(args.session_dir, api_base=args.api_base)
            if rc not in {0, 2}:
                return rc
            time.sleep(args.interval)
    return lib.run_watchdog_once(args.session_dir, api_base=args.api_base)


if __name__ == "__main__":
    raise SystemExit(main())
