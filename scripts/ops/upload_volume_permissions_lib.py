"""Shared helpers for upload-volume permission audit and targeted repair.

Read-only audit paths never mutate the filesystem. Repair is opt-in via a
separate script with dry-run default.
"""

from __future__ import annotations

import errno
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

AUDIT_PRODUCT_REQUIRED_FIELDS = (
    "product_id",
    "path",
    "exists",
    "status",
    "runtime_writable",
    "runtime_uid",
    "runtime_gid",
)


class ProductDirStatus(StrEnum):
    WRITABLE = "writable"
    NOT_WRITABLE = "not_writable"
    MISSING = "missing"
    NOT_A_DIRECTORY = "not_a_directory"
    SYMLINK = "symlink"
    ERROR = "error"


@dataclass(frozen=True)
class AuditScanError:
    code: str
    message: str
    path: str | None = None

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "code": self.code,
            "message": self.message,
            "path": self.path,
        }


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
class AuditRunResult:
    inspections: list[ProductDirInspection]
    scan_error: AuditScanError | None = None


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


def _lstat_path(path: Path) -> os.stat_result | AuditScanError:
    try:
        return path.lstat()
    except FileNotFoundError:
        return AuditScanError(
            "path_missing",
            f"path does not exist: {path}",
            str(path),
        )
    except OSError as exc:
        return AuditScanError(
            "path_inaccessible",
            str(exc),
            str(path),
        )


def validate_upload_layout(upload_root: Path) -> AuditScanError | None:
    """Fail-closed layout checks before a full products scan."""
    root = resolve_upload_root(upload_root)
    root_stat = _lstat_path(root)
    if isinstance(root_stat, AuditScanError):
        if root_stat.code == "path_missing":
            return AuditScanError(
                "upload_root_missing",
                root_stat.message,
                root_stat.path,
            )
        return AuditScanError(
            "upload_root_inaccessible",
            root_stat.message,
            root_stat.path,
        )
    if stat.S_ISLNK(root_stat.st_mode):
        return AuditScanError(
            "upload_root_symlink",
            f"upload root is a symlink: {root}",
            str(root),
        )
    if not stat.S_ISDIR(root_stat.st_mode):
        return AuditScanError(
            "upload_root_not_directory",
            f"upload root is not a directory: {root}",
            str(root),
        )

    products = root / PRODUCTS_SUBDIR
    products_stat = _lstat_path(products)
    if isinstance(products_stat, AuditScanError):
        if products_stat.code == "path_missing":
            return AuditScanError(
                "products_missing",
                f"products directory does not exist: {products}",
                str(products),
            )
        return AuditScanError(
            "products_inaccessible",
            products_stat.message,
            str(products),
        )
    if stat.S_ISLNK(products_stat.st_mode):
        return AuditScanError(
            "products_symlink",
            f"products path is a symlink: {products}",
            str(products),
        )
    if not stat.S_ISDIR(products_stat.st_mode):
        return AuditScanError(
            "products_not_directory",
            f"products path is not a directory: {products}",
            str(products),
        )
    return None


def enumerate_product_ids(upload_root: Path) -> tuple[list[int], AuditScanError | None]:
    layout_error = validate_upload_layout(upload_root)
    if layout_error is not None:
        return [], layout_error

    root = resolve_upload_root(upload_root)
    products = root / PRODUCTS_SUBDIR
    product_ids: list[int] = []
    try:
        with os.scandir(products) as entries:
            for entry in entries:
                if entry.is_symlink():
                    continue
                if not entry.is_dir(follow_symlinks=False):
                    continue
                if not PRODUCT_ID_RE.fullmatch(entry.name):
                    continue
                product_ids.append(int(entry.name))
    except OSError as exc:
        return [], AuditScanError(
            "products_enumerate_failed",
            str(exc),
            str(products),
        )
    product_ids.sort()
    return product_ids, None


def iter_product_ids(upload_root: Path) -> Iterator[int]:
    ids, error = enumerate_product_ids(upload_root)
    if error is not None:
        return
    yield from ids


def audit_upload_root(
    upload_root: Path,
    *,
    product_ids: Iterable[int] | None = None,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> AuditRunResult:
    root = resolve_upload_root(upload_root)
    scan_error: AuditScanError | None = None
    if product_ids is None:
        ids, scan_error = enumerate_product_ids(root)
        if scan_error is not None:
            return AuditRunResult([], scan_error)
        resolved_ids = ids
    else:
        layout_error = validate_upload_layout(root)
        if layout_error is not None:
            return AuditRunResult([], layout_error)
        resolved_ids = list(product_ids)

    inspections = [
        inspect_product_dir(root, pid, runtime_uid=runtime_uid, runtime_gid=runtime_gid)
        for pid in resolved_ids
    ]
    return AuditRunResult(inspections, None)


def audit_payload(
    upload_root: Path,
    result: AuditRunResult,
    *,
    runtime_uid: int = RUNTIME_UID,
    runtime_gid: int = RUNTIME_GID,
) -> dict[str, Any]:
    inspections = result.inspections
    non_writable = sum(
        1
        for row in inspections
        if row.status
        in (ProductDirStatus.NOT_WRITABLE, ProductDirStatus.SYMLINK, ProductDirStatus.NOT_A_DIRECTORY)
        or (row.status == ProductDirStatus.ERROR)
    )
    errors = sum(1 for row in inspections if row.status == ProductDirStatus.ERROR)
    missing = sum(1 for row in inspections if row.status == ProductDirStatus.MISSING)
    scan_payload = (
        {"ok": True}
        if result.scan_error is None
        else result.scan_error.to_json_dict()
    )
    return {
        "schema_version": AUDIT_SCHEMA_VERSION,
        "root": str(resolve_upload_root(upload_root)),
        "runtime_uid": runtime_uid,
        "runtime_gid": runtime_gid,
        "scan": scan_payload,
        "summary": {
            "total": len(inspections),
            "writable": sum(1 for row in inspections if row.status == ProductDirStatus.WRITABLE),
            "non_writable": non_writable,
            "missing": missing,
            "errors": errors,
        },
        "products": [row.to_json_dict() for row in inspections],
    }


def audit_exit_code(result: AuditRunResult) -> int:
    if result.scan_error is not None:
        return 1
    for row in result.inspections:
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


def _require_o_nofollow() -> None:
    if not hasattr(os, "O_NOFOLLOW"):
        raise OSError(
            errno.EOPNOTSUPP,
            "O_NOFOLLOW is unavailable; refusing path-based ownership repair",
        )


def _fchown_chmod_metadata(
    fd: int,
    *,
    uid: int,
    gid: int,
    mode: int,
    expect_dir: bool,
) -> None:
    st = os.fstat(fd)
    if stat.S_ISLNK(st.st_mode):
        raise OSError(errno.ELOOP, "refusing to modify symlink target")
    if expect_dir:
        if not stat.S_ISDIR(st.st_mode):
            raise OSError(errno.ENOTDIR, "expected directory file descriptor")
    elif not stat.S_ISREG(st.st_mode):
        raise OSError(errno.EISDIR, "expected regular file file descriptor")
    os.fchown(fd, uid, gid)
    os.fchmod(fd, mode)


def apply_product_repair(
    upload_root: Path,
    product_id: int,
    planned: list[PlannedChange],
) -> None:
    """Apply planned metadata changes using no-follow descriptor operations."""
    _require_o_nofollow()
    if not planned:
        return

    product_path = product_dir_path(upload_root, product_id)
    dir_changes = [c for c in planned if c.change == "chown_chmod_directory"]
    file_changes = [c for c in planned if c.change == "chown_chmod_file"]
    if len(dir_changes) > 1:
        raise ValueError("multiple directory changes in one product repair plan")

    dir_fd = os.open(
        product_path,
        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
    )
    try:
        if dir_changes:
            change = dir_changes[0]
            _fchown_chmod_metadata(
                dir_fd,
                uid=change.after_uid,
                gid=change.after_gid,
                mode=change.after_mode,
                expect_dir=True,
            )
        for change in file_changes:
            name = Path(change.path).name
            if name in {".", ".."} or "/" in name:
                raise ValueError(f"unsafe planned file name: {name!r}")
            file_fd = os.open(
                name,
                os.O_RDONLY | os.O_NOFOLLOW,
                dir_fd=dir_fd,
            )
            try:
                _fchown_chmod_metadata(
                    file_fd,
                    uid=change.after_uid,
                    gid=change.after_gid,
                    mode=change.after_mode,
                    expect_dir=False,
                )
            finally:
                os.close(file_fd)
    finally:
        os.close(dir_fd)


def apply_planned_change(change: PlannedChange) -> None:
    raise RuntimeError(
        "apply_planned_change is deprecated; use apply_product_repair for TOCTOU-safe apply"
    )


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


def _parse_audit_status(raw: Any, index: int) -> ProductDirStatus:
    if not isinstance(raw, str):
        raise ValueError(f"products[{index}] status must be string")
    try:
        return ProductDirStatus(raw)
    except ValueError as exc:
        raise ValueError(f"products[{index}] invalid status: {raw!r}") from exc


def _validate_audit_product_record(
    item: dict[str, Any],
    index: int,
    *,
    expected_root: Path,
    runtime_uid: int,
    runtime_gid: int,
) -> ProductDirStatus:
    for field in AUDIT_PRODUCT_REQUIRED_FIELDS:
        if field not in item:
            raise ValueError(f"products[{index}] missing required field: {field}")

    if "path" in item and not isinstance(item["path"], str):
        raise ValueError(f"products[{index}] path must be string when present")

    pid_raw = item["product_id"]
    if isinstance(pid_raw, bool) or not isinstance(pid_raw, int):
        raise ValueError(f"products[{index}] product_id must be integer")
    if pid_raw < 1:
        raise ValueError(f"products[{index}] invalid product_id")

    exists = item["exists"]
    if not isinstance(exists, bool):
        raise ValueError(f"products[{index}] exists must be boolean")

    runtime_writable = item["runtime_writable"]
    if not isinstance(runtime_writable, bool):
        raise ValueError(f"products[{index}] runtime_writable must be boolean")

    record_uid = item["runtime_uid"]
    record_gid = item["runtime_gid"]
    if isinstance(record_uid, bool) or not isinstance(record_uid, int):
        raise ValueError(f"products[{index}] runtime_uid must be integer")
    if isinstance(record_gid, bool) or not isinstance(record_gid, int):
        raise ValueError(f"products[{index}] runtime_gid must be integer")
    if record_uid != runtime_uid or record_gid != runtime_gid:
        raise ValueError(f"products[{index}] runtime identity does not match expected runtime")

    status = _parse_audit_status(item["status"], index)
    expected_path = product_dir_path(expected_root, pid_raw)
    if Path(item["path"]) != expected_path:
        raise ValueError(f"products[{index}] path does not match product_id")

    if status == ProductDirStatus.WRITABLE:
        if not runtime_writable:
            raise ValueError(
                f"products[{index}] inconsistent status=writable with runtime_writable=false"
            )
        if not exists:
            raise ValueError(
                f"products[{index}] inconsistent status=writable with exists=false"
            )
    elif status == ProductDirStatus.MISSING:
        if exists:
            raise ValueError(
                f"products[{index}] inconsistent status=missing with exists=true"
            )
        if runtime_writable:
            raise ValueError(
                f"products[{index}] inconsistent status=missing with runtime_writable=true"
            )
    elif runtime_writable:
        raise ValueError(
            f"products[{index}] inconsistent status={status.value} with runtime_writable=true"
        )

    return status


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

        status = _validate_audit_product_record(
            item,
            index,
            expected_root=expected_root,
            runtime_uid=runtime_uid,
            runtime_gid=runtime_gid,
        )
        pid = int(item["product_id"])
        if pid in seen:
            raise ValueError(f"duplicate product_id in audit file: {pid}")
        seen.add(pid)

        if status == ProductDirStatus.WRITABLE:
            continue
        selected.append(pid)

    if not selected:
        raise ValueError("audit file contains no repair candidates (non-writable products)")
    return selected


def stable_audit_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
