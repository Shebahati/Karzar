"""Issue #247: read-only local backup evidence, not proof of offsite recovery."""

import datetime as dt
import os
import pwd
import re
import stat
import sys
import tempfile
import time
from pathlib import Path

REPO = "Shebahati/Karzar"
LIVE_ROOT = Path("/opt/karzar/Karzar")
CRON = Path("/etc/cron.d/karzar-backup")
HOST_SECRETS = Path("/opt/karzar/.deploy-secrets")
MAX_AGE = 24 * 3600
DB_PATTERN = re.compile(r"karzar_[0-9]{8}_[0-9]{6}\.sql\.gz")
UPLOAD_PATTERN = re.compile(r"karzar_uploads_[0-9]{8}_[0-9]{6}\.tar\.gz")


def guard() -> bool:
    sha = os.environ.get("GITHUB_SHA", "")
    return (
        os.environ.get("GITHUB_ACTIONS") == "true"
        and os.environ.get("RUNNER_ENVIRONMENT") == "self-hosted"
        and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and os.environ.get("GITHUB_REPOSITORY") == REPO
        and os.environ.get("GITHUB_REF") == "refs/heads/main"
        and bool(re.fullmatch(r"[a-f0-9]{40}", sha))
        and os.environ.get("EXPECTED_SHA") == sha
        and pwd.getpwuid(os.getuid()).pw_name == "github-runner"
    )


def inspect_path(path: Path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return "MISSING", None
    except OSError:
        return "UNREADABLE", None
    if not stat.S_ISREG(info.st_mode):
        return "NOT_REGULAR", None
    return "PRESENT", info


def fresh(timestamp: float, now: float) -> bool:
    return 0 <= now - timestamp <= MAX_AGE


def latest_backup(directory: Path, pattern: re.Pattern, now: float) -> str:
    try:
        if not stat.S_ISDIR(directory.lstat().st_mode):
            return "INVALID_DIRECTORY"
        files = []
        unreadable = False
        for path in directory.iterdir():
            if not pattern.fullmatch(path.name):
                continue
            status, info = inspect_path(path)
            if status == "UNREADABLE":
                unreadable = True
            if info is not None and info.st_size > 0:
                files.append(info.st_mtime)
        if any(fresh(timestamp, now) for timestamp in files):
            return "FRESH_METADATA_ONLY"
        if unreadable:
            return "UNREADABLE"
        return "STALE_OR_FUTURE" if files else "MISSING_OR_EMPTY"
    except FileNotFoundError:
        return "MISSING_DIRECTORY"
    except OSError:
        return "UNREADABLE"


def read_small_regular(path: Path, limit: int = 16384) -> str:
    # Never follow symlinks or read special files; no raw content reaches logs.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("invalid file")
        with os.fdopen(fd, "rb", closefd=False) as reader:
            content = reader.read(limit + 1)
        if len(content) > limit:
            raise ValueError("file too large")
        return content.decode("utf-8")
    finally:
        os.close(fd)


def success_marker(directory: Path, now: float) -> tuple[str, str]:
    success = directory / "offsite-last-success.txt"
    status, info = inspect_path(success)
    if info is None:
        return status, "UNKNOWN"
    try:
        content = read_small_regular(success)
        fields = {}
        for line in content.splitlines():
            key, sep, value = line.partition("=")
            if key in {"timestamp_utc", "exit_status", "destination_type", "summary"}:
                if not sep or key in fields:
                    return "INVALID", "UNKNOWN"
                fields[key] = value
        kind = fields.get("destination_type", "")
        if kind not in {"s3", "rsync"}:
            return "INVALID", "UNKNOWN"
        stamp = dt.datetime.strptime(
            fields["timestamp_utc"], "%Y-%m-%dT%H:%M:%SZ"
        ).replace(tzinfo=dt.timezone.utc).timestamp()
        if fields.get("exit_status") != "0" or fields.get("summary") != "offsite sync ok":
            return "INVALID", "UNKNOWN"
        if not fresh(stamp, now) or not fresh(info.st_mtime, now):
            return "STALE_OR_FUTURE", kind.upper()
        if abs(stamp - info.st_mtime) > 300:
            return "INCONSISTENT_TIMESTAMP", kind.upper()
        failure_status, failure = inspect_path(directory / "offsite-last-failure.txt")
        if failure_status != "MISSING" and failure is None:
            return "FAILURE_MARKER_UNKNOWN", kind.upper()
        if failure is not None and failure.st_mtime >= info.st_mtime:
            return "FAILURE_NOT_OLDER", kind.upper()
        return "FRESH_LOCAL_MARKER_ONLY", kind.upper()
    except (OSError, ValueError, KeyError, OverflowError):
        return "UNREADABLE_OR_INVALID", "UNKNOWN"


def cron_evidence(path: Path) -> str:
    status, info = inspect_path(path)
    if info is None:
        return status
    if info.st_uid != 0 or info.st_mode & 0o022:
        return "UNTRUSTED_METADATA"
    try:
        lines = read_small_regular(path).splitlines()
        for hour_min, name in (
            ("15 3", "backup_db.sh"),
            ("30 3", "backup_uploads.sh"),
            ("45 3", "backup_offsite_sync.sh"),
        ):
            expected = hour_min + " * * * root "
            if not any(line.startswith(expected) and name in line for line in lines):
                return "EXPECTED_ENTRIES_NOT_FOUND"
        return "EXPECTED_ENTRIES_PRESENT_NOT_EXECUTION_PROOF"
    except (OSError, ValueError):
        return "UNREADABLE_OR_INVALID"


def metadata_only(path: Path) -> str:
    # Secret files are never opened, sourced, copied, or parsed.
    status, info = inspect_path(path)
    if info is None:
        return status
    return "PRESENT_CONTENT_NOT_INSPECTED"


def evidence(root: Path, cron: Path, secrets: Path, now: float) -> dict[str, str]:
    directory = root / "backups"
    db = latest_backup(directory, DB_PATTERN, now)
    uploads = latest_backup(directory, UPLOAD_PATTERN, now)
    # Reject a symlink/non-directory before inspecting any marker inside it.
    if db in {"INVALID_DIRECTORY", "MISSING_DIRECTORY", "UNREADABLE"}:
        marker, kind = "DIRECTORY_UNAVAILABLE", "UNKNOWN"
    else:
        marker, kind = success_marker(directory, now)
    return {
        "LOCAL_DB_BACKUP": db,
        "LOCAL_UPLOADS_BACKUP": uploads,
        "OFFSITE_SYNC_LOCAL_MARKER": marker,
        "OFFSITE_DESTINATION_TYPE_HINT": kind,
        "BACKUP_CRON": cron_evidence(cron),
        "REPO_ENV_METADATA": metadata_only(root / ".env"),
        "HOST_SECRETS_METADATA": metadata_only(secrets),
        "OFFSITE_CONFIGURATION": "OWNER_VERIFICATION_REQUIRED",
        "OFFSITE_REMOTE_SYNC": "NOT_PROVEN",
        "OFFSITE_RESTORE": "NOT_TESTED",
        "RECOVERY_RELEASE_GATE": "NOT_PROVEN",
    }


def selftest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        directory = root / "backups"
        directory.mkdir()
        now = time.time()
        backup = directory / "karzar_20261214_031500.sql.gz"
        uploads = directory / "karzar_uploads_20261214_033000.tar.gz"
        marker = directory / "offsite-last-success.txt"
        failure = directory / "offsite-last-failure.txt"
        assert latest_backup(directory, DB_PATTERN, now) == "MISSING_OR_EMPTY"
        backup.touch()
        assert latest_backup(directory, DB_PATTERN, now) == "MISSING_OR_EMPTY"
        backup.write_bytes(b"synthetic")
        uploads.write_bytes(b"synthetic")
        for path in (backup, uploads):
            os.utime(path, (now - 60, now - 60))
        assert latest_backup(directory, DB_PATTERN, now) == "FRESH_METADATA_ONLY"
        assert latest_backup(directory, UPLOAD_PATTERN, now) == "FRESH_METADATA_ONLY"
        os.utime(backup, (now - MAX_AGE - 1, now - MAX_AGE - 1))
        assert latest_backup(directory, DB_PATTERN, now) == "STALE_OR_FUTURE"
        assert success_marker(directory, now) == ("MISSING", "UNKNOWN")
        marker.symlink_to(uploads)
        assert success_marker(directory, now) == ("NOT_REGULAR", "UNKNOWN")
        marker.unlink()
        stamp = dt.datetime.fromtimestamp(now - 60, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        marker.write_text(
            f"timestamp_utc={stamp}\nexit_status=0\nsummary=offsite sync ok\n"
            "destination_type=s3\ndestination=PRIVATE_SYNTHETIC_VALUE\n",
            encoding="utf-8",
        )
        os.utime(marker, (now - 60, now - 60))
        assert success_marker(directory, now) == ("FRESH_LOCAL_MARKER_ONLY", "S3")
        failure.touch()
        assert success_marker(directory, now) == ("FAILURE_NOT_OLDER", "S3")
        failure.unlink()
        marker.write_text("timestamp_utc=invalid\n", encoding="utf-8")
        assert success_marker(directory, now) == ("INVALID", "UNKNOWN")
        secrets = root / ".deploy-secrets"
        secrets.write_text("PRIVATE_SYNTHETIC_VALUE", encoding="utf-8")
        result = evidence(root, root / "cron", secrets, now)
        assert result["RECOVERY_RELEASE_GATE"] == "NOT_PROVEN"
        assert result["HOST_SECRETS_METADATA"] == "PRESENT_CONTENT_NOT_INSPECTED"
        assert "PRIVATE_SYNTHETIC_VALUE" not in repr(result)
    print("BACKUP_RECOVERY_PREFLIGHT_SELFTEST=PASS")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--selftest"]:
            selftest()
        elif sys.argv[1:] or not guard():
            print("MANUAL_MAIN_RUNNER_GUARD=FAIL")
            sys.exit(1)
        else:
            print("MANUAL_MAIN_RUNNER_GUARD=PASS")
            for key, value in evidence(LIVE_ROOT, CRON, HOST_SECRETS, time.time()).items():
                print(f"{key}={value}")
            print("READ_ONLY_EVIDENCE=COLLECTED (not approval to deploy)")
    except (OSError, ValueError, KeyError, AssertionError) as exc:
        # Never stringify exceptions with host paths or contents.
        print("BACKUP_RECOVERY_PREFLIGHT=BLOCKED " + type(exc).__name__)
        sys.exit(1)
