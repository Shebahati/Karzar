#!/usr/bin/env python3
"""Targeted repair of product upload directory ownership and modes (dry-run default)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts.ops.upload_volume_permissions_lib import (
    DEFAULT_UPLOAD_ROOT,
    REPAIR_CONFIRM_TOKEN,
    RUNTIME_GID,
    RUNTIME_UID,
    TARGET_DIR_MODE,
    TARGET_FILE_MODE,
    ProductDirStatus,
    apply_product_repair,
    format_human_report,
    load_audit_file,
    parse_product_id,
    plan_product_dir_repair,
    product_ids_from_audit_file,
    resolve_upload_root,
    verify_product_dir_repair,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Repair ownership/modes for explicitly selected product upload directories. "
            "Dry-run unless --apply is supplied."
        )
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_UPLOAD_ROOT,
        help=f"Upload volume root (default: {DEFAULT_UPLOAD_ROOT})",
    )
    parser.add_argument(
        "--product-id",
        action="append",
        dest="product_ids",
        metavar="ID",
        help="Product ID to repair (repeatable).",
    )
    parser.add_argument(
        "--from-audit-file",
        type=Path,
        metavar="PATH",
        help="Select non-writable product IDs from a validated audit JSON file.",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply metadata changes (requires --confirm).",
    )
    parser.add_argument(
        "--confirm",
        metavar="TOKEN",
        help=f"Authorization token required with --apply (use {REPAIR_CONFIRM_TOKEN}).",
    )
    parser.add_argument(
        "--runtime-uid",
        type=int,
        default=RUNTIME_UID,
        help=f"Target runtime UID (default: {RUNTIME_UID})",
    )
    parser.add_argument(
        "--runtime-gid",
        type=int,
        default=RUNTIME_GID,
        help=f"Target runtime GID (default: {RUNTIME_GID})",
    )
    parser.add_argument(
        "--continue-on-error",
        action="store_true",
        help=(
            "With --apply, continue processing later product IDs after a failure. "
            "Default is fail-fast: stop at the first apply/verify/unavailable error."
        ),
    )
    return parser


def _print_plan_header(root: Path, product_ids: list[int], apply: bool, args: argparse.Namespace) -> None:
    mode = "APPLY" if apply else "DRY-RUN"
    print(f"mode={mode}")
    print(f"root={root}")
    print(f"selected_product_ids={','.join(str(pid) for pid in product_ids)}")
    print(
        f"target_directory_owner={args.runtime_uid}:{args.runtime_gid} mode={oct(TARGET_DIR_MODE)} "
        f"target_file_owner={args.runtime_uid}:{args.runtime_gid} mode={oct(TARGET_FILE_MODE)}"
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if not args.product_ids and not args.from_audit_file:
        print("Provide --product-id and/or --from-audit-file", file=sys.stderr)
        return 2
    if args.apply and args.confirm != REPAIR_CONFIRM_TOKEN:
        print(
            f"--apply requires --confirm {REPAIR_CONFIRM_TOKEN}",
            file=sys.stderr,
        )
        return 2

    try:
        root = resolve_upload_root(args.root)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    selected: list[int] = []
    if args.product_ids:
        try:
            selected.extend(parse_product_id(raw) for raw in args.product_ids)
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    if args.from_audit_file:
        try:
            audit_data = load_audit_file(args.from_audit_file)
            from_audit = product_ids_from_audit_file(
                audit_data,
                expected_root=root,
                runtime_uid=args.runtime_uid,
                runtime_gid=args.runtime_gid,
            )
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2
        selected.extend(from_audit)

    # Preserve order while deduplicating.
    deduped: list[int] = []
    seen: set[int] = set()
    for pid in selected:
        if pid in seen:
            continue
        seen.add(pid)
        deduped.append(pid)
    if not deduped:
        print("No product IDs selected", file=sys.stderr)
        return 2

    _print_plan_header(root, deduped, args.apply, args)
    fail_fast = args.apply and not args.continue_on_error

    exit_code = 0
    for product_id in deduped:
        plan, skipped, inspection = plan_product_dir_repair(
            root,
            product_id,
            runtime_uid=args.runtime_uid,
            runtime_gid=args.runtime_gid,
        )
        print(format_human_report([inspection]))
        for skip in skipped:
            print(f"skipped path={skip.path} reason={skip.reason}")
        if inspection.status in (
            ProductDirStatus.MISSING,
            ProductDirStatus.ERROR,
            ProductDirStatus.SYMLINK,
            ProductDirStatus.NOT_A_DIRECTORY,
        ):
            print(f"product_id={product_id} repair_unavailable status={inspection.status.value}")
            exit_code = 1
            if fail_fast:
                print("fail_fast=true stopped_after_product_failure=true", file=sys.stderr)
                break
            continue
        if plan is None or not plan.has_changes():
            print(f"product_id={product_id} already_correct=true")
        for change in plan.display_changes() if plan is not None else []:
            print(
                f"planned path={change.path} change={change.change} "
                f"before={change.before_uid}:{change.before_gid}:{oct(change.before_mode or 0)} "
                f"after={change.after_uid}:{change.after_gid}:{oct(change.after_mode)}"
            )
        if args.apply and plan is not None and plan.has_changes():
            try:
                apply_product_repair(plan)
            except OSError as exc:
                print(
                    f"apply_failed product_id={product_id} error={exc}",
                    file=sys.stderr,
                )
                exit_code = 1
                if fail_fast:
                    print("fail_fast=true stopped_after_product_failure=true", file=sys.stderr)
                    break
                continue
            ok, reason = verify_product_dir_repair(
                root,
                product_id,
                runtime_uid=args.runtime_uid,
                runtime_gid=args.runtime_gid,
            )
            if not ok:
                print(
                    f"post_verify_failed product_id={product_id} reason={reason}",
                    file=sys.stderr,
                )
                exit_code = 1
                if fail_fast:
                    print("fail_fast=true stopped_after_product_failure=true", file=sys.stderr)
                    break
            else:
                print(f"post_verify_ok product_id={product_id}")

    if not args.apply:
        print("Dry-run complete; no changes applied.")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
