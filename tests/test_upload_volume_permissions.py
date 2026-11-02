"""Tests for upload volume permission audit and targeted repair utilities."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts.ops import upload_volume_permissions_lib as lib
from scripts.ops.audit_upload_volume_permissions import main as audit_main
from scripts.ops.repair_upload_product_dir_permissions import main as repair_main


def _audit_result(root: Path, **kwargs):
    return lib.audit_upload_root(root, **kwargs)


def _audit_file_wrapper(root: Path, products: list[dict]) -> dict:
    return {
        "schema_version": lib.AUDIT_SCHEMA_VERSION,
        "root": str(root.resolve()),
        "runtime_uid": lib.RUNTIME_UID,
        "runtime_gid": lib.RUNTIME_GID,
        "scan": {"ok": True},
        "summary": {"total": len(products), "writable": 0, "non_writable": 0, "missing": 0, "errors": 0},
        "products": products,
    }


def _product_record(root: Path, product_id: int, **overrides) -> dict:
    row = lib.inspect_product_dir(root, product_id)
    record = row.to_json_dict()
    record.update(overrides)
    return record

def _upload_root(tmp_path: Path) -> Path:
    root = tmp_path / "uploads"
    (root / "products").mkdir(parents=True)
    return root


def _product_dir(root: Path, product_id: int) -> Path:
    path = root / "products" / str(product_id)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _chown(path: Path, uid: int, gid: int) -> None:
    try:
        os.chown(path, uid, gid)
    except PermissionError:
        pytest.skip("root required to set arbitrary ownership in tests")


def _can_chown_other() -> bool:
    try:
        probe = Path("/tmp/karzar_upload_perm_probe")
        probe.write_text("x")
        os.chown(probe, os.getuid(), os.getgid())
        os.chown(probe, 65534, 65534)
        os.chown(probe, os.getuid(), os.getgid())
        probe.unlink(missing_ok=True)
        return True
    except (OSError, PermissionError):
        return False


class TestModeMath:
    def test_legacy_group_not_writable_for_runtime(self):
        st = SimpleNamespace(
            st_mode=stat.S_IFDIR | 0o775, st_uid=1000, st_gid=1000
        )
        assert not lib.directory_writable_for(100, 101, st)

    def test_runtime_owner_writable(self):
        st = SimpleNamespace(st_mode=stat.S_IFDIR | 0o775, st_uid=100, st_gid=101)
        assert lib.directory_writable_for(100, 101, st)


class TestPathSafety:
    def test_invalid_product_id(self):
        with pytest.raises(ValueError):
            lib.parse_product_id("0")
        with pytest.raises(ValueError):
            lib.parse_product_id("../1")

    def test_product_dir_path_rejects_symlink_escape(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        outside = tmp_path / "outside"
        outside.mkdir()
        link = root / "products" / "99"
        link.symlink_to(outside)
        # Path is under products/ but must not be followed for repair selection.
        assert lib.product_dir_path(root, 99) == link
        row = lib.inspect_product_dir(root, 99)
        assert row.status == lib.ProductDirStatus.SYMLINK

    def test_symlink_products_root_rejected(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        products = root / "products"
        real_products = tmp_path / "real_products"
        real_products.mkdir()
        products.rmdir()
        products.symlink_to(real_products)
        with pytest.raises(ValueError):
            lib.resolve_products_root(root)


class TestAudit:
    def test_writable_directory(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        path = _product_dir(root, 10)
        _chown(path, 100, 101)
        os.chmod(path, 0o775)
        row = lib.inspect_product_dir(root, 10)
        assert row.status == lib.ProductDirStatus.WRITABLE
        assert row.runtime_writable is True

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set non-owner uid")
    def test_legacy_not_writable(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        path = _product_dir(root, 11)
        _chown(path, 1000, 1000)
        os.chmod(path, 0o775)
        row = lib.inspect_product_dir(root, 11)
        assert row.status == lib.ProductDirStatus.NOT_WRITABLE
        assert row.runtime_writable is False

    def test_missing_directory(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        row = lib.inspect_product_dir(root, 999)
        assert row.status == lib.ProductDirStatus.MISSING

    def test_symlink_product_dir(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        target = tmp_path / "elsewhere"
        target.mkdir()
        link = root / "products" / "12"
        link.symlink_to(target)
        row = lib.inspect_product_dir(root, 12)
        assert row.status == lib.ProductDirStatus.SYMLINK

    def test_audit_json_stable(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        result = _audit_result(root, product_ids=[1])
        payload = lib.audit_payload(root, result)
        text = lib.stable_audit_json(payload)
        assert json.loads(text)["schema_version"] == lib.AUDIT_SCHEMA_VERSION
        assert json.loads(text)["scan"]["ok"] is True

    def test_audit_cli_exit_nonzero_on_bad_dir(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        if not _can_chown_other():
            pytest.skip("cannot set legacy ownership")
        path = _product_dir(root, 55)
        _chown(path, 1000, 1000)
        os.chmod(path, 0o775)
        code = audit_main(["--root", str(root), "--product-id", "55"])
        assert code == 1


class TestAuditScanLayout:
    def test_empty_products_directory_succeeds(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        assert audit_main(["--root", str(root)]) == 0

    def test_missing_upload_root_fails(self, tmp_path: Path):
        missing = tmp_path / "missing-uploads"
        assert audit_main(["--root", str(missing)]) == 1
        result = _audit_result(missing)
        assert result.scan_error is not None
        assert result.scan_error.code == "upload_root_missing"

    def test_missing_products_directory_fails(self, tmp_path: Path):
        root = tmp_path / "uploads"
        root.mkdir()
        assert audit_main(["--root", str(root)]) == 1
        result = _audit_result(root)
        assert result.scan_error is not None
        assert result.scan_error.code == "products_missing"

    def test_products_not_directory_fails(self, tmp_path: Path):
        root = tmp_path / "uploads"
        root.mkdir()
        (root / "products").write_text("not-a-directory", encoding="utf-8")
        result = _audit_result(root)
        assert result.scan_error is not None
        assert result.scan_error.code == "products_not_directory"

    def test_products_symlink_fails(self, tmp_path: Path):
        root = tmp_path / "uploads"
        target = tmp_path / "elsewhere"
        target.mkdir(parents=True)
        root.mkdir()
        (root / "products").symlink_to(target)
        result = _audit_result(root)
        assert result.scan_error is not None
        assert result.scan_error.code == "products_symlink"

    def test_full_audit_reports_numeric_product_symlink(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 10)
        target = tmp_path / "symlink-target"
        target.mkdir()
        marker = target / "marker.txt"
        marker.write_bytes(b"untouched")
        before_target = target.lstat()
        before_marker = marker.lstat()
        link = root / "products" / "12"
        link.symlink_to(target)
        result = _audit_result(root)
        assert result.scan_error is None
        by_id = {row.product_id: row for row in result.inspections}
        assert 10 in by_id
        assert 12 in by_id
        row = by_id[12]
        assert row.status == lib.ProductDirStatus.SYMLINK
        assert row.path == str(link)
        assert row.error == "product path is a symlink"
        assert audit_main(["--root", str(root)]) == 1
        assert target.lstat().st_ino == before_target.st_ino
        assert marker.lstat().st_ino == before_marker.st_ino
        assert marker.read_bytes() == b"untouched"

    def test_single_product_requires_layout(self, tmp_path: Path):
        root = tmp_path / "uploads"
        root.mkdir()
        assert audit_main(["--root", str(root), "--product-id", "1"]) == 1


class TestRepairDryRunAndApply:
    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_dry_run_does_not_change_metadata(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 20)
        neighbor = _product_dir(root, 21)
        _chown(product, 1000, 1000)
        os.chmod(product, 0o775)
        _chown(neighbor, 1000, 1000)
        file_path = product / "a.jpg"
        file_path.write_bytes(b"abc")
        _chown(file_path, 1000, 1000)
        os.chmod(file_path, 0o664)
        before_product = product.stat()
        before_neighbor = neighbor.stat()
        before_file = file_path.stat()

        code = repair_main(["--root", str(root), "--product-id", "20"])
        assert code == 0
        assert product.stat().st_uid == before_product.st_uid
        assert neighbor.stat().st_uid == before_neighbor.st_uid
        assert file_path.stat().st_uid == before_file.st_uid

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_apply_repairs_only_selected(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 30)
        neighbor = _product_dir(root, 31)
        for path in (product, neighbor):
            _chown(path, 1000, 1000)
            os.chmod(path, 0o775)
        file_path = product / "pic.webp"
        content = b"image-bytes"
        file_path.write_bytes(content)
        _chown(file_path, 1000, 1000)
        os.chmod(file_path, 0o664)
        digest_before = hashlib.sha256(content).hexdigest()

        code = repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "30",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
                "--runtime-uid",
                str(os.getuid()),
                "--runtime-gid",
                str(os.getgid()),
            ]
        )
        assert code == 0
        assert product.stat().st_uid == os.getuid()
        assert (product.stat().st_mode & 0o777) == lib.TARGET_DIR_MODE
        assert file_path.stat().st_uid == os.getuid()
        assert (file_path.stat().st_mode & 0o777) == lib.TARGET_FILE_MODE
        assert hashlib.sha256(file_path.read_bytes()).hexdigest() == digest_before
        assert neighbor.stat().st_uid == 1000

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_idempotent_second_run(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 32)
        _chown(product, 1000, 1000)
        os.chmod(product, 0o775)
        argv = [
            "--root",
            str(root),
            "--product-id",
            "32",
            "--apply",
            "--confirm",
            lib.REPAIR_CONFIRM_TOKEN,
            "--runtime-uid",
            str(os.getuid()),
            "--runtime-gid",
            str(os.getgid()),
        ]
        assert repair_main(argv) == 0
        assert repair_main(argv) == 0

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_post_repair_audit_writable(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 33)
        _chown(product, 1000, 1000)
        os.chmod(product, 0o775)
        repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "33",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
                "--runtime-uid",
                str(os.getuid()),
                "--runtime-gid",
                str(os.getgid()),
            ]
        )
        row = lib.inspect_product_dir(
            root, 33, runtime_uid=os.getuid(), runtime_gid=os.getgid()
        )
        assert row.runtime_writable is True

    def test_symlink_child_not_modified(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 40)
        target = tmp_path / "secret"
        target.write_bytes(b"secret")
        link = product / "link.jpg"
        link.symlink_to(target)
        before = os.lstat(link)
        repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "40",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
                "--runtime-uid",
                str(os.getuid()),
                "--runtime-gid",
                str(os.getgid()),
            ]
        )
        after = os.lstat(link)
        assert stat.S_ISLNK(after.st_mode)
        assert after.st_uid == before.st_uid


class TestUploadRootSymlink:
    def test_upload_root_symlink_rejected(self, tmp_path: Path):
        real = tmp_path / "real-uploads"
        real.mkdir()
        link = tmp_path / "uploads-link"
        link.symlink_to(real)
        with pytest.raises(ValueError, match="symlink"):
            lib.resolve_upload_root(link)
        result = _audit_result(link)
        assert result.scan_error is not None
        assert result.scan_error.code == "upload_root_invalid"


class TestToctouInodeBinding:
    def _plan(self, root: Path, product_id: int) -> lib.ProductRepairPlan:
        product = root / "products" / str(product_id)
        os.chmod(product, 0o755)
        for entry in product.iterdir():
            if entry.is_file():
                os.chmod(entry, 0o600)
        plan, _, inspection = lib.plan_product_dir_repair(
            root,
            product_id,
            runtime_uid=os.getuid(),
            runtime_gid=os.getgid(),
        )
        assert plan is not None and plan.has_changes()
        assert inspection.status == lib.ProductDirStatus.WRITABLE
        return plan

    def test_apply_rejects_symlink_file_replacement(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 70)
        target = tmp_path / "outside-secret"
        target.write_bytes(b"secret")
        file_path = product / "image.jpg"
        file_path.write_bytes(b"bytes")
        plan = self._plan(root, 70)
        file_path.unlink()
        file_path.symlink_to(target)
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)

    def test_apply_rejects_product_dir_symlink_race(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 71)
        outside = tmp_path / "outside-dir"
        outside.mkdir()
        plan = self._plan(root, 71)
        product.rmdir()
        (root / "products" / "71").symlink_to(outside)
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)

    def test_apply_rejects_products_directory_replacement(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 72)
        (product / "a.jpg").write_bytes(b"x")
        plan = self._plan(root, 72)
        products = root / "products"
        backup = root / "products_backup"
        products.rename(backup)
        replacement = tmp_path / "replacement_products"
        replacement.mkdir()
        (replacement / "72").mkdir()
        products.symlink_to(replacement)
        try:
            with pytest.raises(OSError):
                lib.apply_product_repair(plan)
        finally:
            products.unlink(missing_ok=True)
            backup.rename(products)

    def test_apply_rejects_regular_file_inode_replacement(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 73)
        file_path = product / "keep.jpg"
        file_path.write_bytes(b"original")
        outside = tmp_path / "outside-target"
        outside.write_bytes(b"outside")
        os.chmod(outside, 0o600)
        before_outside = outside.stat()
        plan = self._plan(root, 73)
        before_ino = file_path.stat().st_ino
        file_path.unlink()
        file_path.write_bytes(b"replacement-bytes")
        os.chmod(file_path, 0o600)
        after_stat = file_path.stat()
        # Some environments reuse inode numbers after unlink+create; binding must
        # use size/mtime as well as dev/ino (see InodeIdentity).
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)
        assert outside.stat().st_mode == before_outside.st_mode
        assert file_path.read_bytes() == b"replacement-bytes"
        assert (file_path.stat().st_mode & 0o777) == 0o600
        assert after_stat.st_size != len(b"original") or after_stat.st_ino != before_ino

    def test_apply_rejects_replaced_file_same_length_different_mtime(self, tmp_path: Path):
        """Regression: dev/ino reuse must not allow mutating a replaced file."""
        root = _upload_root(tmp_path)
        product = _product_dir(root, 74)
        file_path = product / "fixedlen.bin"
        payload = b"x" * 32
        file_path.write_bytes(payload)
        plan = self._plan(root, 74)
        file_path.unlink()
        file_path.write_bytes(payload)
        os.utime(file_path, (1, 1))
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)
        assert file_path.read_bytes() == payload

    def test_apply_rejects_replaced_file_with_forged_mtime(self, tmp_path: Path):
        """Adversarial: same size and forged mtime still fail via ctime fingerprint."""
        root = _upload_root(tmp_path)
        product = _product_dir(root, 75)
        file_path = product / "adversarial.bin"
        original = b"a" * 48
        file_path.write_bytes(original)
        plan = self._plan(root, 75)
        assert len(plan.file_changes) == 1
        planned = plan.file_changes[0].identity
        file_path.unlink()
        file_path.write_bytes(original)
        atime_ns = planned.st_mtime_ns
        os.utime(file_path, ns=(atime_ns, planned.st_mtime_ns))
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)
        assert file_path.read_bytes() == original


class TestApplyFdLifecycle:
    @staticmethod
    def _open_fd_count() -> int:
        return len(list(Path("/proc/self/fd").iterdir()))

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    @pytest.mark.skipif(not Path("/proc/self/fd").exists(), reason="/proc/self/fd unavailable")
    def test_apply_closes_fds_when_file_identity_assert_fails(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 80)
        first = product / "a.jpg"
        second = product / "b.jpg"
        first.write_bytes(b"aa")
        second.write_bytes(b"bb")
        for path in (product, first, second):
            _chown(path, 1000, 1000)
            os.chmod(path, 0o775 if path.is_dir() else 0o664)
        plan, _, _ = lib.plan_product_dir_repair(
            root,
            80,
            runtime_uid=os.getuid(),
            runtime_gid=os.getgid(),
        )
        assert plan is not None
        second.unlink()
        second.write_bytes(b"replaced")
        baseline = self._open_fd_count()
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)
        assert self._open_fd_count() == baseline

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    @pytest.mark.skipif(not Path("/proc/self/fd").exists(), reason="/proc/self/fd unavailable")
    def test_apply_closes_fds_when_later_file_open_fails(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 81)
        keep = product / "keep.jpg"
        gone = product / "gone.jpg"
        keep.write_bytes(b"x")
        gone.write_bytes(b"y")
        for path in (product, keep, gone):
            _chown(path, 1000, 1000)
            os.chmod(path, 0o775 if path.is_dir() else 0o664)
        plan, _, _ = lib.plan_product_dir_repair(
            root,
            81,
            runtime_uid=os.getuid(),
            runtime_gid=os.getgid(),
        )
        assert plan is not None and len(plan.file_changes) == 2
        gone.unlink()
        baseline = self._open_fd_count()
        with pytest.raises(OSError):
            lib.apply_product_repair(plan)
        assert self._open_fd_count() == baseline


class TestFchownFchmodDiagnostics:
    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_fchmod_failure_after_fchown_reports_partial_state(self, tmp_path: Path, monkeypatch):
        root = _upload_root(tmp_path)
        product = _product_dir(root, 82)
        _chown(product, 1000, 1000)
        os.chmod(product, 0o775)
        plan, _, _ = lib.plan_product_dir_repair(
            root,
            82,
            runtime_uid=os.getuid(),
            runtime_gid=os.getgid(),
        )
        assert plan is not None

        real_fchmod = os.fchmod

        def _fail_product_dir_fchmod(fd: int, mode: int) -> None:
            st = os.fstat(fd)
            if stat.S_ISDIR(st.st_mode):
                raise OSError(1, "simulated fchmod failure after fchown")
            real_fchmod(fd, mode)

        monkeypatch.setattr(os, "fchmod", _fail_product_dir_fchmod)
        with pytest.raises(OSError, match="fchmod to .* failed after fchown succeeded"):
            lib.apply_product_repair(plan)
        st = product.stat()
        assert st.st_uid == os.getuid()
        assert st.st_gid == os.getgid()
        assert (st.st_mode & 0o777) == 0o775


class TestRepairFailFast:
    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_apply_fail_fast_stops_after_first_unavailable(self, tmp_path: Path, capsys):
        root = _upload_root(tmp_path)
        _product_dir(root, 90)
        code = repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "99999",
                "--product-id",
                "91",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
                "--runtime-uid",
                str(os.getuid()),
                "--runtime-gid",
                str(os.getgid()),
            ]
        )
        out = capsys.readouterr().out
        assert code == 1
        assert "product_id=99999" in out
        assert "product_id=91" not in out

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_apply_fail_fast_emits_marker(self, tmp_path: Path, capsys):
        root = _upload_root(tmp_path)
        code = repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "99999",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
            ]
        )
        captured = capsys.readouterr()
        assert code == 1
        assert "fail_fast=true stopped_after_product_failure=true" in captured.err

    @pytest.mark.skipif(not _can_chown_other(), reason="cannot set legacy ownership")
    def test_continue_on_error_processes_later_products(self, tmp_path: Path, capsys):
        root = _upload_root(tmp_path)
        _product_dir(root, 92)
        code = repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "99998",
                "--product-id",
                "92",
                "--apply",
                "--confirm",
                lib.REPAIR_CONFIRM_TOKEN,
                "--continue-on-error",
                "--runtime-uid",
                str(os.getuid()),
                "--runtime-gid",
                str(os.getgid()),
            ]
        )
        out = capsys.readouterr().out
        assert code == 1
        assert "product_id=99998" in out
        assert "product_id=92" in out
        assert "post_verify_ok product_id=92" in out

    def test_dry_run_does_not_fail_fast_on_unavailable(self, tmp_path: Path, capsys):
        root = _upload_root(tmp_path)
        _product_dir(root, 93)
        code = repair_main(
            [
                "--root",
                str(root),
                "--product-id",
                "99997",
                "--product-id",
                "93",
            ]
        )
        out = capsys.readouterr().out
        assert code == 1
        assert "product_id=99997" in out
        assert "product_id=93" in out


class TestAuditManifest:
    def test_rejects_root_mismatch(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        other = tmp_path / "other"
        other.mkdir()
        record = _product_record(
            root,
            1,
            runtime_writable=False,
            status=lib.ProductDirStatus.NOT_WRITABLE.value,
        )
        data = _audit_file_wrapper(root, [record])
        data["root"] = str(other)
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_manipulated_path(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        record = _product_record(
            root,
            1,
            path=str(root / "products" / "999"),
            runtime_writable=False,
            status=lib.ProductDirStatus.NOT_WRITABLE.value,
        )
        data = _audit_file_wrapper(root, [record])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_non_string_path(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        record = _product_record(root, 1)
        record["path"] = 123
        data = _audit_file_wrapper(root, [record])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_missing_required_fields(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        data = _audit_file_wrapper(root, [{"product_id": 1}])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_invalid_status(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        record = _product_record(root, 1, status="bogus")
        data = _audit_file_wrapper(root, [record])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_inconsistent_writable_flag(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        record = _product_record(
            root,
            1,
            runtime_writable=False,
            status=lib.ProductDirStatus.WRITABLE.value,
        )
        data = _audit_file_wrapper(root, [record])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_rejects_duplicate_product_ids(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        record = _product_record(
            root,
            1,
            runtime_writable=False,
            status=lib.ProductDirStatus.NOT_WRITABLE.value,
        )
        data = _audit_file_wrapper(root, [record, dict(record)])
        with pytest.raises(ValueError):
            lib.product_ids_from_audit_file(data, expected_root=root)

    def test_from_audit_file_cli(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        if not _can_chown_other():
            pytest.skip("cannot set legacy ownership")
        _product_dir(root, 50)
        path = root / "products" / "50"
        _chown(path, 1000, 1000)
        os.chmod(path, 0o775)
        audit_path = tmp_path / "audit.json"
        result = _audit_result(root, product_ids=[50])
        audit_path.write_text(
            lib.stable_audit_json(lib.audit_payload(root, result)),
            encoding="utf-8",
        )
        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        code = repair_main(
            [
                "--root",
                str(root),
                "--from-audit-file",
                str(audit_path),
                "--runtime-uid",
                str(audit_data["runtime_uid"]),
                "--runtime-gid",
                str(audit_data["runtime_gid"]),
            ]
        )
        assert code == 0


class TestRepairRefusals:
    def test_apply_requires_confirm(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        _product_dir(root, 1)
        assert (
            repair_main(["--root", str(root), "--product-id", "1", "--apply"]) == 2
        )

    def test_refuse_outside_root_via_invalid_id(self, tmp_path: Path):
        root = _upload_root(tmp_path)
        assert repair_main(["--root", str(root), "--product-id", "01"]) == 2
