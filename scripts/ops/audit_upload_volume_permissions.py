#!/usr/bin/env python3
"""Read-only audit of product upload directory permissions for the API runtime user."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from scripts.ops.upload_volume_permissions_lib import (
    DEFAULT_UPLOAD_ROOT,
    RUNTIME_GID,
    RUNTIME_UID,
    audit_exit_code,
    audit_payload,
    audit_upload_root,
    format_human_report,
    parse_product_id,
    resolve_upload_root,
    stable_audit_json,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Read-only audit of product upload directory writability."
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
        help="Inspect one product directory (repeatable). Default: all product dirs.",
    )
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON.")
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
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        root = resolve_upload_root(args.root)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    product_ids = None
    if args.product_ids:
        try:
            product_ids = [parse_product_id(raw) for raw in args.product_ids]
        except ValueError as exc:
            print(str(exc), file=sys.stderr)
            return 2

    result = audit_upload_root(
        root,
        product_ids=product_ids,
        runtime_uid=args.runtime_uid,
        runtime_gid=args.runtime_gid,
    )
    payload = audit_payload(
        root,
        result,
        runtime_uid=args.runtime_uid,
        runtime_gid=args.runtime_gid,
    )

    if args.json:
        sys.stdout.write(stable_audit_json(payload))
    else:
        if result.scan_error is not None:
            print(
                f"scan_error code={result.scan_error.code} path={result.scan_error.path} "
                f"message={result.scan_error.message}"
            )
        print(format_human_report(result.inspections))
        summary = payload["summary"]
        print(
            f"summary total={summary['total']} writable={summary['writable']} "
            f"non_writable={summary['non_writable']} missing={summary['missing']} "
            f"errors={summary['errors']}"
        )

    return audit_exit_code(result)


if __name__ == "__main__":
    raise SystemExit(main())
