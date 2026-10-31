"""Shared helpers for upload-volume permission audit and targeted repair.

Read-only audit paths never mutate the filesystem. Repair is opt-in via a
separate script with dry-run default.
"""

from __future__ import annotations

import json
import os
import re
import stat
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

AUDIT_SCHEMA_VERSION = 1

DEFAULT_UPLOAD_ROOT = Path("/app/data/uploads")
PRODUCTS_SUBDIR = "products"

RUNTIME_UID = 100
RUNTIME_GID = 101

TARGET_DIR_MODE = 0o775
TARGET_FILE_MODE = 0o664

PRODUCT_ID_RE = re.compile(r"^[1-9][0-9]*$")

REPAIR_CONFIRM_TOKEN = "APPLY"


class ProductDirStatus(StrEnum):
    WRITABLE = "writable"
    NOT_WRITABLE = "not_writable"
    MISSING = "missing"
    NOT_A_DIRECTORY = "not_a_directory"
    SYMLINK = "symlink"
    ERROR = "error"


@dataclass(frozen=True)
class ProductDirInspection:
    product_id: int
    path: str
    exists: bool
    dir_uid: int | None
    dir_gid: int | None
    dir_mode: int | None
    runtime_uid: int
    runtime_gid: int
    runtime_writable: bool
    status: ProductDirStatus
    error: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["status"] = self.status.value
        return payload


@dataclass(frozen=True)
class PlannedChange:
    path: str
    change: str
    before_uid: int | None
    before_gid: int | None
    before_mode: int | None
    after_uid: int
    after_gid: int
    after_mode: int


@dataclass(frozen=True)
class SkippedEntry:
    path: str
    reason: str


def parse_product_id(raw: str) -> int:
    text = raw.strip()
    if not PRODUCT_ID_RE.fullmatch(text):
        raise ValueError(f"invalid product id: {raw!r}")
    return int(text)


def resolve_upload_root(root: Path) -> Path:
    try:
        resolved = root.resolve()
    except OSError as exc:
        raise ValueError(f"cannot resolve uploads root: {exc}") from exc
    return resolved


def resolve_products_root(upload_root: Path) -> Path:
    root = resolve_upload_root(upload_root)
    products = root / PRODUCTS_SUBDIR
    if products.is_symlink():
        raise ValueError(f"products path is a symlink: {products}")
    return products


def product_dir_path(upload_root: Path, product_id: int) -> Path:
    if product_id < 1:
        raise ValueError("product_id must be positive")
    products = resolve_products_root(upload_root)
    name = str(product_id)
    if not PRODUCT_ID_RE.fullmatch(name):
        raise ValueError(f"invalid product id: {product_id}")
    candidate = products / name
    try:
        relative = candidate.relative_to(products)
    except ValueError as exc:
        raise ValueError(f"refusing path outside uploads products root: {candidate}") from exc
    if ".." in relative.parts:
        raise ValueError(f"refusing path outside uploads products root: {candidate}")
    return candidate


def _mode_triplet_for_identity(
    mode: int, uid: int, gid: int, owner_uid: int, owner_gid: int
) -> int:
    bits = mode & 0o777
    if uid == owner_uid:
        return (bits >> 6) & 7
    if gid == owner_gid:
        return (bits >> 3) & 7
    return bits & 7


def mode_allows(
    *,
    mode: int,
    owner_uid: int,
    owner_gid: int,
    subject_uid: int,
    subject_gid: int,
    need_read: bool = False,
    need_write: bool = False,
    need_exec: bool = False,
) -> bool:
    triplet = _mode_triplet_for_identity(
        mode, subject_uid, subject_gid, owner_uid, owner_gid
    )
    if need_read and not (triplet & 4):
        return False
    if need_write and not (triplet & 2):
        return False
    if need_exec and not (triplet & 1):
        return False
    return True


def directory_writable_for(subject_uid: int, subject_gid: int, st: os.stat_result) -> bool:
    if not stat.S_ISDIR(st.st_mode):
        return False
    return mode_allows(
        mode=st.st_mode,
        owner_uid=st.st_uid,
        owner_gid=st.st_gid,
        subject_uid=subject_uid,
        subject_gid=subject_gid,
        need_write=True,
        need_exec=True,
    )


def inspect_product_dir(
    upload_root: Path,
    product_id: int,
    *,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> ProductDirInspection:
    try:
        path = product_dir_path(upload_root, product_id)
    except ValueError as exc:
        return ProductDirInspection(
            product_id=product_id,
            path=str(upload_root / PRODUCTS_SUBDIR / str(product_id)),
            exists=False,
            dir_uid=None,
            dir_gid=None,
            dir_mode=None,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.ERROR,
            error=str(exc),
        )

    path_str = str(path)
    try:
        st = path.lstat()
    except FileNotFoundError:
        return ProductDirInspection(
            product_id=product_id,
            path=path_str,
            exists=False,
            dir_uid=None,
            dir_gid=None,
            dir_mode=None,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.MISSING,
            error=None,
        )
    except OSError as exc:
        return ProductDirInspection(
            product_id=product_id,
            path=path_str,
            exists=False,
            dir_uid=None,
            dir_gid=None,
            dir_mode=None,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.ERROR,
            error=str(exc),
        )

    if stat.S_ISLNK(st.st_mode):
        return ProductDirInspection(
            product_id=product_id,
            path=path_str,
            exists=True,
            dir_uid=st.st_uid,
            dir_gid=st.st_gid,
            dir_mode=st.st_mode,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.SYMLINK,
            error="product path is a symlink",
        )

    if not stat.S_ISDIR(st.st_mode):
        return ProductDirInspection(
            product_id=product_id,
            path=path_str,
            exists=True,
            dir_uid=st.st_uid,
            dir_gid=st.st_gid,
            dir_mode=st.st_mode,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.NOT_A_DIRECTORY,
            error="product path is not a directory",
        )

    writable = directory_writable_for(runtime_uid, runtime_gid, st)
    status = ProductDirStatus.WRITABLE if writable else ProductDirStatus.NOT_WRITABLE
    return ProductDirInspection(
        product_id=product_id,
        path=path_str,
        exists=True,
        dir_uid=st.st_uid,
        dir_gid=st.st_gid,
        dir_mode=st.st_mode & 0o777,
        runtime_uid=runtime_uid,
        runtime_gid=runtime_gid,
        runtime_writable=writable,
        status=status,
        error=None,
    )


def iter_product_ids(upload_root: Path) -> Iterator[int]:
    products = resolve_products_root(upload_root)
    if not products.is_dir():
        return
    for entry in sorted(products.iterdir(), key=lambda p: p.name):
        if entry.is_symlink():
            continue
        if not entry.is_dir():
            continue
        if not PRODUCT_ID_RE.fullmatch(entry.name):
            continue
        yield int(entry.name)


def audit_upload_root(
    upload_root: Path,
    *,
    product_ids: Iterable[int] | None = None,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> list[ProductDirInspection]:
    root = resolve_upload_root(upload_root)
    ids = list(product_ids) if product_ids is not None else list(iter_product_ids(root))
    return [
        inspect_product_dir(root, pid, runtime_uid=runtime_uid, runtime_gid=runtime_gid)
        for pid in ids
    ]


def audit_payload(
    upload_root: Path,
    inspections: list[ProductDirInspection],
    *,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> dict[str, Any]:
    non_writable = sum(
        1
        for row in inspections
        if row.status
        in (ProductDirStatus.NOT_WRITABLE, ProductDirStatus.SYMLINK, ProductDirStatus.NOT_A_DIRECTORY)
        or (row.status == ProductDirStatus.ERROR)
    )
    errors = sum(1 for row in inspections if row.status == ProductDirStatus.ERROR)
    missing = sum(1 for row in inspections if row.status == ProductDirStatus.MISSING)
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "root": str(resolve_upload_root(upload_root)),
        "runtime_uid": runtime_uid,
        "runtime_gid": runtime_gid,
        "summary": {
            "total": len(inspections),
            "writable": sum(1 for row in inspections if row.status == ProductDirStatus.WRITABLE),
            "non_writable": non_writable,
            "missing": missing,
            "errors": errors,
        },
        "products": [row.to_json_dict() for row in inspections],
    }


def audit_exit_code(inspections: list[ProductDirInspection]) -> int:
    for row in inspections:
        if row.status == ProductDirStatus.WRITABLE:
            continue
        return 1
    return 0


def format_mode(mode: int | None) -> str:
    if mode is None:
        return "-"
    return oct(mode & 0o777)


def format_human_report(inspections: list[ProductDirInspection]) -> str:
    lines: list[str] = []
    for row in inspections:
        lines.append(
            f"product_id={row.product_id} path={row.path} exists={row.exists} "
            f"owner={row.dir_uid}:{row.dir_gid} mode={format_mode(row.dir_mode)} "
            f"runtime={row.runtime_uid}:{row.runtime_gid} writable={row.runtime_writable} "
            f"status={row.status.value}"
            + (f" error={row.error}" if row.error else "")
        )
    return "\n".join(lines)


def _needs_metadata_change(
    st: os.stat_result, uid: int, gid: int, mode: int
) -> bool:
    return st.st_uid != uid or st.st_gid != gid or (st.st_mode & 0o777) != mode


def plan_product_dir_repair(
    upload_root: Path,
    product_id: int,
    *,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> tuple[list[PlannedChange], list[SkippedEntry], ProductDirInspection]:
    inspection = inspect_product_dir(
        upload_root, product_id, runtime_uid=runtime_uid, runtime_gid=runtime_gid
    )
    planned: list[PlannedChange] = []
    skipped: list[SkippedEntry] = []

    if inspection.status in (
        ProductDirStatus.MISSING,
        ProductDirStatus.ERROR,
        ProductDirStatus.SYMLINK,
        ProductDirStatus.NOT_A_DIRECTORY,
    ):
        return planned, skipped, inspection

    path = Path(inspection.path)
    try:
        st = path.lstat()
    except OSError as exc:
        return planned, skipped, ProductDirInspection(
            product_id=inspection.product_id,
            path=inspection.path,
            exists=inspection.exists,
            dir_uid=inspection.dir_uid,
            dir_gid=inspection.dir_gid,
            dir_mode=inspection.dir_mode,
            runtime_uid=inspection.runtime_uid,
            runtime_gid=inspection.runtime_gid,
            runtime_writable=False,
            status=ProductDirStatus.ERROR,
            error=str(exc),
        )

    if _needs_metadata_change(st, runtime_uid, runtime_gid, TARGET_DIR_MODE):
        planned.append(
            PlannedChange(
                path=str(path),
                change="chown_chmod_directory",
                before_uid=st.st_uid,
                before_gid=st.st_gid,
                before_mode=st.st_mode & 0o777,
                after_uid=runtime_uid,
                after_gid=runtime_gid,
                after_mode=TARGET_DIR_MODE,
            )
        )

    try:
        entries = list(os.scandir(path))
    except OSError as exc:
        skipped.append(SkippedEntry(path=str(path), reason=f"scandir_failed:{exc}"))
        return planned, skipped, inspection

    for entry in entries:
        entry_path = Path(entry.path)
        try:
            est = entry_path.lstat()
        except OSError as exc:
            skipped.append(SkippedEntry(path=str(entry_path), reason=f"lstat_failed:{exc}"))
            continue
        if stat.S_ISLNK(est.st_mode):
            skipped.append(SkippedEntry(path=str(entry_path), reason="symlink_skipped"))
            continue
        if stat.S_ISDIR(est.st_mode):
            skipped.append(
                SkippedEntry(
                    path=str(entry_path),
                    reason="nested_directory_skipped",
                )
            )
            continue
        if not stat.S_ISREG(est.st_mode):
            skipped.append(
                SkippedEntry(path=str(entry_path), reason="non_regular_file_skipped")
            )
            continue
        if _needs_metadata_change(est, runtime_uid, runtime_gid, TARGET_FILE_MODE):
            planned.append(
                PlannedChange(
                    path=str(entry_path),
                    change="chown_chmod_file",
                    before_uid=est.st_uid,
                    before_gid=est.st_gid,
                    before_mode=est.st_mode & 0o777,
                    after_uid=runtime_uid,
                    after_gid=runtime_gid,
                    after_mode=TARGET_FILE_MODE,
                )
            )

    return planned, skipped, inspection


def apply_planned_change(change: PlannedChange) -> None:
    os.chown(change.path, change.after_uid, change.after_gid)
    os.chmod(change.path, change.after_mode)


def verify_product_dir_repair(
    upload_root: Path,
    product_id: int,
    *,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> tuple[bool, str]:
    inspection = inspect_product_dir(
        upload_root, product_id, runtime_uid=runtime_uid, runtime_gid=runtime_gid
    )
    if inspection.status != ProductDirStatus.WRITABLE:
        return False, f"post_verify_not_writable status={inspection.status.value}"
    path = Path(inspection.path)
    try:
        st = path.lstat()
    except OSError as exc:
        return False, f"post_verify_lstat_failed:{exc}"
    if st.st_uid != runtime_uid or st.st_gid != runtime_gid:
        return False, "post_verify_directory_owner_mismatch"
    if (st.st_mode & 0o777) != TARGET_DIR_MODE:
        return False, "post_verify_directory_mode_mismatch"

    try:
        entries = list(os.scandir(path))
    except OSError as exc:
        return False, f"post_verify_scandir_failed:{exc}"

    for entry in entries:
        entry_path = Path(entry.path)
        try:
            est = entry_path.lstat()
        except OSError as exc:
            return False, f"post_verify_entry_lstat_failed:{exc}"
        if stat.S_ISLNK(est.st_mode):
            continue
        if stat.S_ISDIR(est.st_mode):
            continue
        if not stat.S_ISREG(est.st_mode):
            continue
        if est.st_uid != runtime_uid or est.st_gid != runtime_gid:
            return False, f"post_verify_file_owner_mismatch path={entry_path}"
        if (est.st_mode & 0o777) != TARGET_FILE_MODE:
            return False, f"post_verify_file_mode_mismatch path={entry_path}"
    return True, "ok"


def load_audit_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"invalid audit file: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("audit file root must be a JSON object")
    return data


def product_ids_from_audit_file(
    data: dict[str, Any],
    *,
    expected_root: Path,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> list[int]:
    version = data.get("schema_version")
    if version != AUDIT_SCHEMA_VERSION:
        raise ValueError(f"unsupported schema_version: {version!r}")

    file_root = data.get("root")
    if not isinstance(file_root, str) or not file_root.strip():
        raise ValueError("audit file missing root")
    if resolve_upload_root(Path(file_root)) != resolve_upload_root(expected_root):
        raise ValueError("audit file root does not match --root")

    file_uid = data.get("runtime_uid")
    file_gid = data.get("runtime_gid")
    if file_uid != runtime_uid or file_gid != runtime_gid:
        raise ValueError("audit file runtime identity does not match expected runtime")

    products = data.get("products")
    if not isinstance(products, list):
        raise ValueError("audit file missing products array")

    selected: list[int] = []
    seen: set[int] = set()
    for index, item in enumerate(products):
        if not isinstance(item, dict):
            raise ValueError(f"products[{index}] must be an object")
        if "product_id" not in item:
            raise ValueError(f"products[{index}] missing product_id")
        pid_raw = item["product_id"]
        if isinstance(pid_raw, bool) or not isinstance(pid_raw, int):
            raise ValueError(f"products[{index}] product_id must be integer")
        if pid_raw < 1:
            raise ValueError(f"products[{index}] invalid product_id")
        if "path" in item and isinstance(item["path"], str):
            expected = product_dir_path(expected_root, pid_raw)
            if Path(item["path"]) != expected:
                raise ValueError(f"products[{index}] path does not match product_id")
        writable = item.get("runtime_writable")
        status = item.get("status")
        if writable is True:
            continue
        if status == ProductDirStatus.WRITABLE.value:
            continue
        if pid_raw in seen:
            raise ValueError(f"duplicate product_id in audit file: {pid_raw}")
        seen.add(pid_raw)
        selected.append(pid_raw)

    if not selected:
        raise ValueError("audit file contains no repair candidates (non-writable products)")
    return selected


def stable_audit_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
