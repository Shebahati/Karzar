"""Nginx Batch 01 product-image writer freeze — library (no production side effects on import)."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

FREEZE_MARKER_PREFIX = "karzar-batch01-freeze generation="

DEFAULT_PRODUCTION_PATHS = {
    "nginx_binary": "/usr/sbin/nginx",
    "sites_enabled_karzar": "/etc/nginx/sites-enabled/karzar",
    "maps_conf": "/etc/nginx/conf.d/karzar-batch01-freeze.maps.conf",
    "server_snippet": "/etc/nginx/snippets/karzar-batch01-freeze-if.conf",
    "sessions_root": "/var/lib/karzar/nginx-freeze-sessions",
}

PRODUCTION_MUTATION_ENV = "KARZAR_ALLOW_PRODUCTION_NGINX_MUTATION"
ISOLATED_ROOT_ENV = "KARZAR_NGINX_FREEZE_ISOLATED_ROOT"

DEFAULT_MAX_FREEZE_SECONDS = 4 * 3600
MAX_FREEZE_SECONDS = 24 * 3600
DEFAULT_ACTIVATION_LEASE_SECONDS = 120
WATCHDOG_READY_FILENAME = "watchdog.ready.json"
WATCHDOG_HEARTBEAT_FILENAME = "watchdog.heartbeat.json"
ROLLBACK_LOCK_FILENAME = ".rollback.lock"

MAP_VAR_URI = "karzar_uri_is_product_images"
MAP_VAR_METHOD = "karzar_method_is_mutating"
MAP_VAR_FLAG = "karzar_freeze_product_image_writes"

CONTROLLER_OWNED_LABELS = ("maps_conf", "server_snippet")


class FreezeState(str, Enum):
    BASELINE_VERIFIED = "BASELINE_VERIFIED"
    BACKUP_VERIFIED = "BACKUP_VERIFIED"
    FREEZE_PREPARED = "FREEZE_PREPARED"
    FREEZE_ACTIVATING = "FREEZE_ACTIVATING"
    FREEZE_ACTIVE_VERIFIED = "FREEZE_ACTIVE_VERIFIED"
    FREEZE_VERIFICATION_FAILED = "FREEZE_VERIFICATION_FAILED"
    ROLLBACK_REQUESTED = "ROLLBACK_REQUESTED"
    ROLLBACK_IN_PROGRESS = "ROLLBACK_IN_PROGRESS"
    DEACTIVATING = "DEACTIVATING"
    BASELINE_RESTORED_VERIFIED = "BASELINE_RESTORED_VERIFIED"
    MANUAL_RECOVERY_REQUIRED = "MANUAL_RECOVERY_REQUIRED"


DEACTIVATE_IN_PROGRESS_EXIT = 6
SUPERVISION_REATTACH_FAILED_EXIT = 7


@dataclass
class SystemdSupervisionResult:
    ok: bool
    unit: str
    returncode: int
    detail: str
    main_pid: int | None = None


class WatchdogMode(str, Enum):
    ACTIVATION = "activation"
    LEASE = "lease"


class ControllerError(Exception):
    def __init__(self, message: str, *, exit_code: int = 1) -> None:
        super().__init__(message)
        self.exit_code = exit_code


@dataclass
class PathLayout:
    root: Path | None = None

    def nginx_binary(self) -> Path:
        if self.root:
            return self.root / "sbin/nginx"
        return Path(DEFAULT_PRODUCTION_PATHS["nginx_binary"])

    def sites_karzar(self) -> Path:
        if self.root:
            return self.root / "etc/nginx/sites-enabled/karzar"
        return Path(DEFAULT_PRODUCTION_PATHS["sites_enabled_karzar"])

    def maps_conf(self) -> Path:
        if self.root:
            return self.root / "etc/nginx/conf.d/karzar-batch01-freeze.maps.conf"
        return Path(DEFAULT_PRODUCTION_PATHS["maps_conf"])

    def server_snippet(self) -> Path:
        if self.root:
            return self.root / "etc/nginx/snippets/karzar-batch01-freeze-if.conf"
        return Path(DEFAULT_PRODUCTION_PATHS["server_snippet"])

    def sessions_root(self) -> Path:
        if self.root:
            return self.root / "var/lib/karzar/nginx-freeze-sessions"
        return Path(DEFAULT_PRODUCTION_PATHS["sessions_root"])

    def nginx_conf(self) -> Path:
        if self.root:
            return self.root / "etc/nginx/nginx.conf"
        return Path("/etc/nginx/nginx.conf")

    def nginx_prefix(self) -> Path:
        return self.root if self.root else Path("/")


@dataclass
class ReloadResult:
    ok: bool
    mechanism: str
    output: str
    returncode: int


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_isolated_root(candidate: Path) -> Path:
    """Resolve and reject roots that overlap live production nginx state."""
    try:
        root = candidate.expanduser().resolve(strict=True)
    except OSError as exc:
        raise ControllerError(f"invalid isolated root: {exc}", exit_code=2) from exc
    if not root.is_dir():
        raise ControllerError("isolated root must be a directory", exit_code=2)
    if root == Path("/"):
        raise ControllerError("refusing isolated root / (overlaps production nginx)", exit_code=2)
    prod_layout = PathLayout()
    prod_targets = (
        prod_layout.maps_conf(),
        prod_layout.server_snippet(),
        prod_layout.sites_karzar(),
        prod_layout.sessions_root(),
    )
    for target in prod_targets:
        try:
            prod = target.resolve()
        except OSError:
            prod = target
        if root == prod:
            raise ControllerError(
                f"isolated root equals production path {prod}",
                exit_code=2,
            )
        try:
            if prod.is_relative_to(root):
                raise ControllerError(
                    f"isolated root {root} contains production path {prod}",
                    exit_code=2,
                )
        except ValueError:
            pass
        try:
            if root.is_relative_to(prod):
                raise ControllerError(
                    f"isolated root {root} lies inside production path {prod}",
                    exit_code=2,
                )
        except ValueError:
            pass
    test_layout = PathLayout(root=root)
    for rel in (test_layout.maps_conf(), test_layout.server_snippet(), test_layout.sessions_root()):
        resolved = rel.resolve()
        if not resolved.is_relative_to(root):
            raise ControllerError(
                f"isolated layout path {resolved} escapes root {root}",
                exit_code=2,
            )
    return root


def layout_from_env() -> PathLayout:
    isolated = os.environ.get(ISOLATED_ROOT_ENV, "").strip()
    if isolated:
        root = validate_isolated_root(Path(isolated))
        return PathLayout(root=root)
    return PathLayout()


def validate_max_freeze_seconds(seconds: int) -> None:
    if seconds <= 0:
        raise ControllerError("--max-freeze-seconds must be positive", exit_code=2)
    if seconds > MAX_FREEZE_SECONDS:
        raise ControllerError(
            f"--max-freeze-seconds exceeds cap ({MAX_FREEZE_SECONDS}s)",
            exit_code=2,
        )


def assert_production_mutation_allowed() -> None:
    if os.environ.get(ISOLATED_ROOT_ENV):
        validate_isolated_root(Path(os.environ[ISOLATED_ROOT_ENV]))
        return
    if os.environ.get(PRODUCTION_MUTATION_ENV) != "1":
        raise ControllerError(
            f"Refusing production nginx mutation without {PRODUCTION_MUTATION_ENV}=1",
            exit_code=2,
        )


def _maybe_test_rollback_abort(phase: str) -> None:
    """Test-only: SIGKILL at a rollback phase when env matches (subprocess isolation)."""
    if os.environ.get("KARZAR_FREEZE_TEST_ROLLBACK_ABORT") == phase:
        os.kill(os.getpid(), signal.SIGKILL)


def _maybe_test_deactivate_abort(phase: str) -> None:
    """Test-only: SIGKILL during deactivation when env matches (subprocess isolation)."""
    if os.environ.get("KARZAR_FREEZE_TEST_DEACTIVATE_ABORT") == phase:
        os.kill(os.getpid(), signal.SIGKILL)


def render_maps_conf(*, generation_id: str, active: bool) -> str:
    gen_line = generation_id if active else "inactive"
    return f"""# Managed by karzar nginx_batch01_freeze_controller — generation={gen_line}
map $uri ${MAP_VAR_URI} {{
    default 0;
    ~^/api/v1/products/[0-9]+/images(/.*)?$ 1;
}}

map $request_method ${MAP_VAR_METHOD} {{
    default 0;
    POST   1;
    PUT    1;
    PATCH  1;
    DELETE 1;
}}

map "${MAP_VAR_URI}:${MAP_VAR_METHOD}" ${MAP_VAR_FLAG} {{
    default 0;
    "1:1"   {1 if active else 0};
}}
"""


def render_server_if_snippet(*, generation_id: str, active: bool) -> str:
    if not active:
        return "# karzar-batch01-freeze inactive\n"
    body = f"{FREEZE_MARKER_PREFIX}{generation_id}"
    return f"""# karzar-batch01-freeze active generation={generation_id}
if (${MAP_VAR_FLAG}) {{
    return 503 "{body}\\n";
}}
"""


def collision_preflight(layout: PathLayout) -> list[str]:
    issues: list[str] = []
    maps = layout.maps_conf()
    if maps.exists():
        text = maps.read_text(encoding="utf-8", errors="replace")
        if MAP_VAR_URI in text and "Managed by karzar nginx_batch01_freeze" not in text:
            issues.append(f"foreign maps content at {maps}")
    sites = layout.sites_karzar()
    if sites.exists() and not sites.is_symlink():
        content = sites.read_text(encoding="utf-8", errors="replace")
        if "karzar-batch01-freeze-if.conf" not in content:
            issues.append(
                "sites-enabled/karzar missing include for karzar-batch01-freeze-if.conf "
                "(one-time include required in api.karzartools.com:443 server block)"
            )
    elif sites.is_symlink():
        try:
            content = sites.read_text(encoding="utf-8", errors="replace")
        except OSError:
            issues.append("sites-enabled/karzar symlink target unreadable")
        else:
            if "karzar-batch01-freeze-if.conf" not in content:
                issues.append(
                    "sites-available target missing include for karzar-batch01-freeze-if.conf"
                )
    return issues


def capture_path_record(path: Path) -> dict[str, Any]:
    if not path.exists() and not path.is_symlink():
        return {"kind": "absent"}
    if path.is_symlink():
        return {
            "kind": "symlink",
            "target": os.readlink(path),
            "mode": path.lstat().st_mode & 0o7777,
        }
    st = path.lstat()
    return {
        "kind": "file",
        "sha256": sha256_file(path),
        "mode": st.st_mode & 0o7777,
    }


def verify_path_unchanged(path: Path, record: dict[str, Any]) -> None:
    current = capture_path_record(path)
    if current != record:
        raise ControllerError(
            f"external drift detected on {path}: expected {record!r} got {current!r}",
            exit_code=3,
        )


def atomic_write_regular_file(path: Path, content: str, *, mode: int = 0o644) -> None:
    if path.is_symlink():
        raise ControllerError(f"refusing to replace symlink with file: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def restore_path_from_record(path: Path, record: dict[str, Any], backup_file: Path) -> None:
    kind = record.get("kind")
    if kind == "absent":
        if path.exists() or path.is_symlink():
            path.unlink()
        return
    if kind == "symlink":
        target = str(record["target"])
        if path.exists() or path.is_symlink():
            path.unlink()
        path.symlink_to(target)
        os.chmod(path, record.get("mode", 0o777), follow_symlinks=False)
        return
    if kind == "file":
        if sha256_file(backup_file) != record.get("sha256"):
            raise ControllerError(f"backup digest mismatch for {path}")
        if path.is_symlink() or path.exists():
            path.unlink()
        shutil.copy2(backup_file, path)
        os.chmod(path, record.get("mode", 0o644))
        return
    raise ControllerError(f"unknown backup record kind for {path}")


def http_probe(
    url: str,
    *,
    method: str = "GET",
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 5.0,
) -> tuple[int, bytes, dict[str, str]]:
    hdrs = dict(headers or {})
    if body is not None and "Content-Type" not in hdrs:
        hdrs["Content-Type"] = "application/json"
    req = Request(url, data=body, method=method, headers=hdrs)
    try:
        with urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers)
    except HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers)
    except URLError as exc:
        return 0, str(exc).encode(), {}


def verify_anonymous_post_baseline(api_base: str) -> tuple[bool, str]:
    url = f"{api_base.rstrip('/')}/api/v1/products/4140/images"
    code, body, headers = http_probe(url, method="POST", body=b"{}")
    ctype = headers.get("Content-Type", "")
    if code in {401, 403} and "json" in ctype.lower():
        return True, f"baseline_auth_reject code={code}"
    return False, f"expected 401/403 json got code={code} ctype={ctype} body={body[:120]!r}"


def verify_freeze_blocked(
    api_base: str,
    *,
    generation_id: str,
    path: str = "/api/v1/products/4140/images",
    method: str = "POST",
) -> tuple[bool, str]:
    url = f"{api_base.rstrip('/')}{path}"
    body = b"{}" if method in {"POST", "PUT", "PATCH"} else None
    code, resp_body, _headers = http_probe(url, method=method, body=body)
    marker = f"{FREEZE_MARKER_PREFIX}{generation_id}".encode()
    if code == 503 and marker in resp_body:
        return True, f"frozen code=503 marker_ok path={path} method={method}"
    return False, (
        f"expected 503+marker path={path} method={method} code={code} body={resp_body[:160]!r}"
    )


def verify_ready(api_base: str) -> tuple[bool, str]:
    url = f"{api_base.rstrip('/')}/ready"
    code, _body, _ = http_probe(url, method="GET")
    if code == 200:
        return True, "ready=200"
    return False, f"ready code={code}"


@dataclass
class ConvergenceResult:
    successes: int
    attempts: int
    failures: list[str]

    @property
    def passed(self) -> bool:
        return self.successes >= max(3, self.attempts // 2 + 1) and not self.failures


def verify_freeze_convergence(
    api_base: str,
    *,
    generation_id: str,
    attempts: int = 8,
    interval_seconds: float = 0.5,
) -> ConvergenceResult:
    paths_methods = [
        ("POST", "/api/v1/products/4140/images"),
        ("POST", "/api/v1/products/4140/images/"),
        ("PATCH", "/api/v1/products/4140/images/1/primary"),
        ("DELETE", "/api/v1/products/4140/images/1"),
        ("PUT", "/api/v1/products/4140/images/1"),
    ]
    failures: list[str] = []
    successes = 0
    for attempt in range(attempts):
        for method, path in paths_methods:
            ok, detail = verify_freeze_blocked(
                api_base, generation_id=generation_id, path=path, method=method
            )
            if ok:
                successes += 1
            else:
                failures.append(f"attempt={attempt} {detail}")
        ok_r, detail_r = verify_ready(api_base)
        if not ok_r:
            failures.append(detail_r)
        else:
            successes += 1
        if attempt + 1 < attempts:
            time.sleep(interval_seconds)
    return ConvergenceResult(
        successes=successes,
        attempts=attempts * len(paths_methods) + attempts,
        failures=failures,
    )


def verify_baseline_convergence(
    api_base: str,
    *,
    attempts: int = 6,
    interval_seconds: float = 0.5,
) -> ConvergenceResult:
    failures: list[str] = []
    successes = 0
    for attempt in range(attempts):
        ok, detail = verify_anonymous_post_baseline(api_base)
        if ok:
            successes += 1
        else:
            failures.append(f"attempt={attempt} {detail}")
        ok_r, detail_r = verify_ready(api_base)
        if not ok_r:
            failures.append(detail_r)
        else:
            successes += 1
        if attempt + 1 < attempts:
            time.sleep(interval_seconds)
    return ConvergenceResult(successes=successes, attempts=attempts * 2, failures=failures)


def nginx_test(layout: PathLayout) -> tuple[bool, str]:
    cmd = [
        str(layout.nginx_binary()),
        "-t",
        "-p",
        str(layout.nginx_prefix()),
        "-c",
        str(layout.nginx_conf()),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, output.strip()


def nginx_reload(layout: PathLayout) -> ReloadResult:
    if layout.root:
        mechanism = "nginx_signal_reload"
        cmd = [
            str(layout.nginx_binary()),
            "-s",
            "reload",
            "-p",
            str(layout.nginx_prefix()),
            "-c",
            str(layout.nginx_conf()),
        ]
    else:
        mechanism = "systemctl_reload_nginx"
        cmd = ["systemctl", "reload", "nginx"]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    output = (proc.stdout or "") + (proc.stderr or "")
    return ReloadResult(
        ok=proc.returncode == 0,
        mechanism=mechanism,
        output=output.strip(),
        returncode=proc.returncode,
    )


def record_reload(ev: SessionEvidence, result: ReloadResult) -> None:
    ev.reload_count += 1
    log_path = ev.session_dir / "reload.log"
    line = (
        f"count={ev.reload_count} mechanism={result.mechanism} "
        f"ok={result.ok} rc={result.returncode}\n"
    )
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line)


@dataclass
class SessionEvidence:
    session_id: str
    generation_id: str
    state: FreezeState
    paths: PathLayout
    session_dir: Path
    files: dict[str, dict[str, Any]] = field(default_factory=dict)
    controller_pid: int = field(default_factory=os.getpid)
    armed: bool = False
    watchdog_mode: WatchdogMode | None = None
    watchdog_pid: int | None = None
    controller_heartbeat_monotonic: float = field(default_factory=time.monotonic)
    activation_deadline_monotonic: float = 0.0
    activation_deadline_unix: float = 0.0
    freeze_lease_until_monotonic: float = 0.0
    freeze_lease_until_unix: float = 0.0
    max_freeze_seconds: int = DEFAULT_MAX_FREEZE_SECONDS
    reload_count: int = 0

    def state_path(self) -> Path:
        return self.session_dir / "state.json"

    def lease_audit_path(self) -> Path:
        return self.session_dir / "lease_audit.jsonl"

    def touch_heartbeat(self) -> None:
        self.controller_heartbeat_monotonic = time.monotonic()

    def append_lease_audit(self, event: str, **fields: Any) -> None:
        payload = {"ts": time.time(), "event": event, **fields}
        with self.lease_audit_path().open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, sort_keys=True) + "\n")

    def save(self) -> None:
        payload = {
            "session_id": self.session_id,
            "generation_id": self.generation_id,
            "state": self.state.value,
            "files": self.files,
            "controller_pid": self.controller_pid,
            "armed": self.armed,
            "watchdog_mode": self.watchdog_mode.value if self.watchdog_mode else None,
            "watchdog_pid": self.watchdog_pid,
            "controller_heartbeat_monotonic": self.controller_heartbeat_monotonic,
            "activation_deadline_monotonic": self.activation_deadline_monotonic,
            "activation_deadline_unix": self.activation_deadline_unix,
            "freeze_lease_until_monotonic": self.freeze_lease_until_monotonic,
            "freeze_lease_until_unix": self.freeze_lease_until_unix,
            "max_freeze_seconds": self.max_freeze_seconds,
            "reload_count": self.reload_count,
            "updated_at": time.time(),
        }
        atomic_write_regular_file(
            self.state_path(), json.dumps(payload, indent=2, sort_keys=True) + "\n"
        )

    @classmethod
    def load(cls, session_dir: Path, layout: PathLayout) -> SessionEvidence:
        data = json.loads(session_dir.joinpath("state.json").read_text(encoding="utf-8"))
        mode_raw = data.get("watchdog_mode")
        return cls(
            session_id=data["session_id"],
            generation_id=data["generation_id"],
            state=FreezeState(data["state"]),
            paths=layout,
            session_dir=session_dir,
            files=data.get("files", {}),
            controller_pid=int(data.get("controller_pid", 0)),
            armed=bool(data.get("armed", False)),
            watchdog_mode=WatchdogMode(mode_raw) if mode_raw else None,
            watchdog_pid=data.get("watchdog_pid"),
            controller_heartbeat_monotonic=float(
                data.get("controller_heartbeat_monotonic", time.monotonic())
            ),
            activation_deadline_monotonic=float(data.get("activation_deadline_monotonic", 0)),
            activation_deadline_unix=float(data.get("activation_deadline_unix", 0)),
            freeze_lease_until_monotonic=float(data.get("freeze_lease_until_monotonic", 0)),
            freeze_lease_until_unix=float(data.get("freeze_lease_until_unix", 0)),
            max_freeze_seconds=int(data.get("max_freeze_seconds", DEFAULT_MAX_FREEZE_SECONDS)),
            reload_count=int(data.get("reload_count", 0)),
        )


def assert_controller_files_unmodified_since_backup(ev: SessionEvidence) -> None:
    mapping = {
        "maps_conf": ev.paths.maps_conf(),
        "server_snippet": ev.paths.server_snippet(),
    }
    for label, path in mapping.items():
        expected = ev.files.get(label)
        if expected is None:
            raise ControllerError(f"missing baseline record for {label}")
        current = capture_path_record(path)
        if current != expected:
            raise ControllerError(
                f"controller-owned drift before mutation on {label}: "
                f"expected {expected!r} got {current!r}"
            )


def create_session_backup(
    layout: PathLayout,
    *,
    session_id: str | None = None,
    max_freeze_seconds: int = DEFAULT_MAX_FREEZE_SECONDS,
) -> SessionEvidence:
    validate_max_freeze_seconds(max_freeze_seconds)
    session_id = session_id or time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:8]
    generation_id = uuid.uuid4().hex[:12]
    session_dir = layout.sessions_root() / session_id
    backup_dir = session_dir / "baseline"
    backup_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, dict[str, Any]] = {}
    mapping = {
        "maps_conf": layout.maps_conf(),
        "server_snippet": layout.server_snippet(),
    }
    for label, path in mapping.items():
        record = capture_path_record(path)
        files[label] = record
        if record["kind"] == "file":
            shutil.copy2(path, backup_dir / f"{label}.bak")
    sites_record = capture_path_record(layout.sites_karzar())
    (session_dir / "sites_karzar.snapshot.json").write_text(
        json.dumps(sites_record, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    ev = SessionEvidence(
        session_id=session_id,
        generation_id=generation_id,
        state=FreezeState.BACKUP_VERIFIED,
        paths=layout,
        session_dir=session_dir,
        files=files,
        max_freeze_seconds=max_freeze_seconds,
    )
    ev.save()
    return ev


def assert_sites_layout_unchanged(ev: SessionEvidence) -> None:
    snap_path = ev.session_dir / "sites_karzar.snapshot.json"
    if not snap_path.exists():
        return
    expected = json.loads(snap_path.read_text(encoding="utf-8"))
    current = capture_path_record(ev.paths.sites_karzar())
    if current != expected:
        raise ControllerError(
            f"sites-enabled/karzar drift detected: expected {expected!r} got {current!r}",
            exit_code=3,
        )


def restore_controller_owned_files(ev: SessionEvidence) -> None:
    backup_dir = ev.session_dir / "baseline"
    mapping = {
        "maps_conf": ev.paths.maps_conf(),
        "server_snippet": ev.paths.server_snippet(),
    }
    for label, target in mapping.items():
        record = ev.files.get(label)
        if record is None:
            raise ControllerError(f"missing file record for {label}")
        backup_file = backup_dir / f"{label}.bak"
        if record["kind"] == "absent":
            if target.exists() or target.is_symlink():
                target.unlink()
            continue
        if record["kind"] == "file" and not backup_file.exists():
            raise ControllerError(f"missing backup file {backup_file}")
        restore_path_from_record(target, record, backup_file)
        verify_path_unchanged(target, record)


def activate_freeze_files(ev: SessionEvidence) -> None:
    for label, path in (
        ("maps_conf", ev.paths.maps_conf()),
        ("server_snippet", ev.paths.server_snippet()),
    ):
        verify_path_unchanged(path, ev.files[label])
    atomic_write_regular_file(
        ev.paths.maps_conf(),
        render_maps_conf(generation_id=ev.generation_id, active=True),
    )
    atomic_write_regular_file(
        ev.paths.server_snippet(),
        render_server_if_snippet(generation_id=ev.generation_id, active=True),
    )


def deactivate_freeze_files(ev: SessionEvidence) -> None:
    maps = ev.paths.maps_conf()
    if maps.exists() or maps.is_symlink():
        maps.unlink()
    atomic_write_regular_file(
        ev.paths.server_snippet(),
        render_server_if_snippet(generation_id=ev.generation_id, active=False),
    )


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def acquire_rollback_lock(session_dir: Path) -> int | None:
    lock_path = session_dir / ROLLBACK_LOCK_FILENAME
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def release_rollback_lock(fd: int | None) -> None:
    if fd is None:
        return
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)


def rollback_lock_unowned(session_dir: Path) -> bool:
    """True when no process currently holds the session rollback flock."""
    lock_path = session_dir / ROLLBACK_LOCK_FILENAME
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return False
    fcntl.flock(fd, fcntl.LOCK_UN)
    os.close(fd)
    return True


def rollback_lock_held(session_dir: Path) -> bool:
    return not rollback_lock_unowned(session_dir)


def watchdog_should_rollback(ev: SessionEvidence) -> tuple[bool, str]:
    if not ev.armed and ev.state not in {
        FreezeState.ROLLBACK_IN_PROGRESS,
        FreezeState.DEACTIVATING,
    }:
        return False, "disarmed"
    if ev.state == FreezeState.DEACTIVATING:
        if rollback_lock_unowned(ev.session_dir):
            return True, "deactivate_abandoned"
        return False, "deactivate_active"
    if ev.state == FreezeState.ROLLBACK_IN_PROGRESS:
        if rollback_lock_unowned(ev.session_dir):
            return True, "rollback_abandoned"
        return False, "rollback_active"
    now = time.monotonic()
    if ev.state in {FreezeState.FREEZE_VERIFICATION_FAILED, FreezeState.ROLLBACK_REQUESTED}:
        return True, f"explicit_failure_state={ev.state.value}"
    if ev.watchdog_mode == WatchdogMode.ACTIVATION and ev.state in {
        FreezeState.FREEZE_PREPARED,
        FreezeState.FREEZE_ACTIVATING,
    }:
        if pid_alive(ev.controller_pid):
            within_monotonic = (
                ev.activation_deadline_monotonic <= 0 or now <= ev.activation_deadline_monotonic
            )
            within_unix = (
                ev.activation_deadline_unix <= 0 or time.time() <= ev.activation_deadline_unix
            )
            if within_monotonic and within_unix:
                return False, "activation_in_progress"
            return True, "activation_deadline_exceeded"
        return True, "controller_dead_during_activation"
    if ev.watchdog_mode == WatchdogMode.LEASE and ev.state == FreezeState.FREEZE_ACTIVE_VERIFIED:
        if ev.freeze_lease_until_unix and time.time() >= ev.freeze_lease_until_unix:
            return True, "freeze_lease_expired"
        if now >= ev.freeze_lease_until_monotonic:
            return True, "freeze_lease_expired"
        return False, "lease_active"
    if ev.watchdog_mode == WatchdogMode.ACTIVATION and ev.state == FreezeState.FREEZE_ACTIVE_VERIFIED:
        return False, "activation_complete_pending_disarm"
    return False, f"no_rollback_for_state={ev.state.value}"


def write_watchdog_ready(session_dir: Path, *, pid: int) -> None:
    payload = {"pid": pid, "ready_monotonic": time.monotonic(), "ready_unix": time.time()}
    atomic_write_regular_file(
        session_dir / WATCHDOG_READY_FILENAME,
        json.dumps(payload, sort_keys=True) + "\n",
    )


def touch_watchdog_heartbeat(session_dir: Path, *, pid: int) -> None:
    payload = {
        "pid": pid,
        "heartbeat_monotonic": time.monotonic(),
        "heartbeat_unix": time.time(),
    }
    atomic_write_regular_file(
        session_dir / WATCHDOG_HEARTBEAT_FILENAME,
        json.dumps(payload, sort_keys=True) + "\n",
    )


def wait_for_watchdog_ready(session_dir: Path, *, expected_pid: int, timeout: float = 5.0) -> None:
    ready_path = session_dir / WATCHDOG_READY_FILENAME
    heartbeat_path = session_dir / WATCHDOG_HEARTBEAT_FILENAME
    deadline = time.monotonic() + timeout
    heartbeat_samples: list[float] = []
    while time.monotonic() < deadline:
        if not pid_alive(expected_pid):
            break
        if ready_path.exists() and heartbeat_path.exists():
            ready = json.loads(ready_path.read_text(encoding="utf-8"))
            if int(ready.get("pid", -1)) != expected_pid:
                time.sleep(0.1)
                continue
            beat = json.loads(heartbeat_path.read_text(encoding="utf-8"))
            if int(beat.get("pid", -1)) != expected_pid:
                time.sleep(0.1)
                continue
            mono = float(beat.get("heartbeat_monotonic", 0))
            if heartbeat_samples and heartbeat_samples[-1] != mono:
                heartbeat_samples.append(mono)
            elif not heartbeat_samples:
                heartbeat_samples.append(mono)
            if len(heartbeat_samples) >= 2:
                return
        time.sleep(0.1)
    raise ControllerError("watchdog readiness handshake failed", exit_code=4)


def stop_watchdog_process(ev: SessionEvidence) -> None:
    if ev.watchdog_pid and pid_alive(ev.watchdog_pid):
        try:
            os.kill(ev.watchdog_pid, signal.SIGTERM)
        except OSError:
            pass
    ready = ev.session_dir / WATCHDOG_READY_FILENAME
    if ready.exists():
        ready.unlink()
    heartbeat = ev.session_dir / WATCHDOG_HEARTBEAT_FILENAME
    if heartbeat.exists():
        heartbeat.unlink()


def discover_armed_session_dirs(layout: PathLayout) -> list[Path]:
    root = layout.sessions_root()
    if not root.exists():
        return []
    sessions: list[Path] = []
    for session_dir in sorted(root.iterdir()):
        if not session_dir.is_dir():
            continue
        state_path = session_dir / "state.json"
        if not state_path.exists():
            continue
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("armed") or data.get("state") in {
            FreezeState.ROLLBACK_IN_PROGRESS.value,
            FreezeState.DEACTIVATING.value,
        }:
            sessions.append(session_dir)
    return sessions


def watchdog_supervision_healthy(
    ev: SessionEvidence,
    *,
    max_heartbeat_age_seconds: float = 6.0,
) -> bool:
    if not ev.watchdog_pid or not pid_alive(ev.watchdog_pid):
        return False
    hb_path = ev.session_dir / WATCHDOG_HEARTBEAT_FILENAME
    if not hb_path.exists():
        return False
    try:
        data = json.loads(hb_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if int(data.get("pid", -1)) != ev.watchdog_pid:
        return False
    beat_unix = float(data.get("heartbeat_unix", 0))
    return beat_unix > 0 and (time.time() - beat_unix) <= max_heartbeat_age_seconds


def start_detached_watchdog(session_dir: Path, api_base: str | None) -> int:
    script = Path(__file__).resolve().parent / "nginx_batch01_freeze_watchdog.py"
    env = os.environ.copy()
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


def ensure_production_systemd_watchdog(
    session_id: str,
    session_dir: Path,
    *,
    timeout: float = 12.0,
) -> SystemdSupervisionResult:
    if os.environ.get(ISOLATED_ROOT_ENV):
        return SystemdSupervisionResult(
            ok=False,
            unit="",
            returncode=0,
            detail="skipped_isolated_root",
        )
    if os.environ.get("KARZAR_FREEZE_SKIP_SYSTEMCTL") == "1":
        return SystemdSupervisionResult(
            ok=False,
            unit="",
            returncode=0,
            detail="skipped_by_env",
        )
    unit = f"karzar-nginx-freeze-watchdog@{session_id}.service"
    start = subprocess.run(
        ["systemctl", "start", unit],
        capture_output=True,
        text=True,
        check=False,
    )
    if start.returncode != 0:
        detail = (start.stderr or start.stdout or "").strip() or f"start rc={start.returncode}"
        (session_dir / "supervision_systemctl_start.log").write_text(
            f"unit={unit} rc={start.returncode}\n{detail}\n",
            encoding="utf-8",
        )
        return SystemdSupervisionResult(
            ok=False,
            unit=unit,
            returncode=start.returncode,
            detail=detail,
        )
    deadline = time.time() + timeout
    main_pid: int | None = None
    while time.time() < deadline:
        show = subprocess.run(
            ["systemctl", "show", unit, "-p", "ActiveState", "-p", "MainPID", "--value"],
            capture_output=True,
            text=True,
            check=False,
        )
        if show.returncode != 0:
            time.sleep(0.2)
            continue
        lines = [line.strip() for line in (show.stdout or "").splitlines() if line.strip()]
        if len(lines) >= 2:
            active_state, pid_raw = lines[0], lines[1]
            if active_state == "active" and pid_raw.isdigit():
                main_pid = int(pid_raw)
                if main_pid > 0 and _heartbeat_matches_pid(session_dir, main_pid):
                    return SystemdSupervisionResult(
                        ok=True,
                        unit=unit,
                        returncode=0,
                        detail="active_with_heartbeat",
                        main_pid=main_pid,
                    )
        time.sleep(0.2)
    (session_dir / "supervision_systemctl_start.log").write_text(
        f"unit={unit} rc=0 but liveness/heartbeat not verified within {timeout}s\n",
        encoding="utf-8",
    )
    return SystemdSupervisionResult(
        ok=False,
        unit=unit,
        returncode=0,
        detail="heartbeat_not_verified",
        main_pid=main_pid,
    )


def _heartbeat_matches_pid(session_dir: Path, pid: int) -> bool:
    hb_path = session_dir / WATCHDOG_HEARTBEAT_FILENAME
    if not hb_path.exists() or not pid_alive(pid):
        return False
    try:
        data = json.loads(hb_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    if int(data.get("pid", -1)) != pid:
        return False
    beat_unix = float(data.get("heartbeat_unix", 0))
    return beat_unix > 0 and (time.time() - beat_unix) <= 8.0


def reattach_session_supervision(ev: SessionEvidence, *, api_base: str | None) -> int:
    if watchdog_supervision_healthy(ev):
        return 0
    if ev.watchdog_pid and pid_alive(ev.watchdog_pid):
        stop_watchdog_process(ev)
    if ev.paths.root:
        pid = start_detached_watchdog(ev.session_dir, api_base)
        try:
            wait_for_watchdog_ready(ev.session_dir, expected_pid=pid, timeout=8.0)
        except ControllerError as exc:
            ev.append_lease_audit("supervision_reattach_failed", mode="detached", error=str(exc))
            (ev.session_dir / "supervision_failed.log").write_text(
                f"detached pid={pid} error={exc}\n",
                encoding="utf-8",
            )
            ev.save()
            return SUPERVISION_REATTACH_FAILED_EXIT
        ev.watchdog_pid = pid
        ev.append_lease_audit("supervision_reattached", watchdog_pid=pid, mode="detached")
        ev.save()
        return 0
    result = ensure_production_systemd_watchdog(ev.session_id, ev.session_dir)
    if not result.ok:
        ev.append_lease_audit(
            "supervision_reattach_failed",
            mode="systemd",
            unit=result.unit,
            detail=result.detail,
            returncode=result.returncode,
        )
        (ev.session_dir / "supervision_failed.log").write_text(
            f"unit={result.unit} detail={result.detail} rc={result.returncode}\n",
            encoding="utf-8",
        )
        ev.save()
        return SUPERVISION_REATTACH_FAILED_EXIT
    ev.watchdog_pid = result.main_pid
    ev.append_lease_audit(
        "supervision_reattached",
        mode="systemd",
        unit=result.unit,
        main_pid=result.main_pid,
    )
    ev.save()
    return 0


def run_post_reboot_recovery(
    layout: PathLayout,
    *,
    api_base: str | None = None,
) -> int:
    """Evaluate armed / stuck sessions; roll back expired; reattach lease supervision."""
    worst = 0
    for session_dir in discover_armed_session_dirs(layout):
        try:
            ev = SessionEvidence.load(session_dir, layout)
            should, why = watchdog_should_rollback(ev)
            if should:
                if ev.state == FreezeState.DEACTIVATING or why == "deactivate_abandoned":
                    rc = execute_deactivation(ev, api_base=api_base, reason=why)
                else:
                    if ev.state == FreezeState.FREEZE_ACTIVE_VERIFIED and why == "freeze_lease_expired":
                        ev.append_lease_audit("lease_expired", why=why)
                        ev.save()
                    rc = execute_rollback(ev, api_base=api_base, reason=why)
                worst = max(worst, rc)
                continue
            if (
                ev.state == FreezeState.FREEZE_ACTIVE_VERIFIED
                and ev.armed
                and ev.watchdog_mode == WatchdogMode.LEASE
            ):
                rc = reattach_session_supervision(ev, api_base=api_base)
                worst = max(worst, rc)
        except Exception as exc:
            (session_dir / "recovery_error.txt").write_text(
                f"{type(exc).__name__}: {exc}\n",
                encoding="utf-8",
            )
            worst = max(worst, 1)
    return worst


def execute_deactivation(
    ev: SessionEvidence,
    *,
    api_base: str | None = None,
    reason: str = "deactivate",
) -> int:
    ev0 = SessionEvidence.load(ev.session_dir, ev.paths)
    resume_abandoned = (
        ev0.state == FreezeState.DEACTIVATING and rollback_lock_unowned(ev0.session_dir)
    )
    if ev0.state == FreezeState.DEACTIVATING and not resume_abandoned:
        return DEACTIVATE_IN_PROGRESS_EXIT
    lock_fd = acquire_rollback_lock(ev.session_dir)
    if lock_fd is None:
        return DEACTIVATE_IN_PROGRESS_EXIT
    try:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        ev.armed = True
        if ev.state != FreezeState.DEACTIVATING:
            ev.state = FreezeState.DEACTIVATING
            ev.append_lease_audit("deactivate_start", reason=reason)
        elif resume_abandoned:
            ev.append_lease_audit("deactivate_resume", reason=reason)
        ev.save()
        deactivate_freeze_files(ev)
        _maybe_test_deactivate_abort("after_files")
        ok, out = nginx_test(ev.paths)
        if not ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.armed = True
            ev.save()
            (ev.session_dir / "deactivate_nginx_test_failed.log").write_text(out, encoding="utf-8")
            return 3
        reload = nginx_reload(ev.paths)
        record_reload(ev, reload)
        ev.save()
        if not reload.ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.armed = True
            ev.save()
            (ev.session_dir / "deactivate_reload_failed.log").write_text(reload.output, encoding="utf-8")
            return 4
        _maybe_test_deactivate_abort("before_verify")
        time.sleep(0.4)
        if api_base:
            conv = verify_baseline_convergence(api_base, attempts=10, interval_seconds=0.3)
            if not conv.passed:
                ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
                ev.armed = True
                ev.save()
                (ev.session_dir / "deactivate_baseline_verify_failed.json").write_text(
                    json.dumps(asdict(conv), indent=2),
                    encoding="utf-8",
                )
                return 5
        ev.state = FreezeState.BASELINE_RESTORED_VERIFIED
        ev.armed = False
        ev.watchdog_mode = None
        ev.append_lease_audit("deactivate_complete", reason=reason)
        ev.save()
        stop_watchdog_process(ev)
        return 0
    except ControllerError as exc:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.armed = True
        ev.save()
        (ev.session_dir / "deactivate_error.txt").write_text(str(exc), encoding="utf-8")
        return 2
    except Exception as exc:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.armed = True
        ev.save()
        (ev.session_dir / "deactivate_error.txt").write_text(
            f"{type(exc).__name__}: {exc}\n",
            encoding="utf-8",
        )
        return 2
    finally:
        release_rollback_lock(lock_fd)


def execute_rollback(
    ev: SessionEvidence,
    *,
    api_base: str | None = None,
    reason: str = "rollback",
) -> int:
    ev0 = SessionEvidence.load(ev.session_dir, ev.paths)
    resume_abandoned = (
        ev0.state == FreezeState.ROLLBACK_IN_PROGRESS
        and rollback_lock_unowned(ev0.session_dir)
    )
    if ev0.state == FreezeState.ROLLBACK_IN_PROGRESS and not resume_abandoned:
        return 0
    lock_fd = acquire_rollback_lock(ev.session_dir)
    if lock_fd is None:
        return 0
    try:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        should, _why = watchdog_should_rollback(ev)
        allowed_states = {
            FreezeState.ROLLBACK_REQUESTED,
            FreezeState.FREEZE_VERIFICATION_FAILED,
            FreezeState.ROLLBACK_IN_PROGRESS,
        }
        if ev.state not in allowed_states and not should and reason != "operator":
            return 0
        if resume_abandoned or ev.state == FreezeState.ROLLBACK_IN_PROGRESS:
            ev.append_lease_audit("rollback_resume", reason=reason)
        else:
            ev.state = FreezeState.ROLLBACK_IN_PROGRESS
            ev.append_lease_audit("rollback_start", reason=reason, rollback_owner_pid=os.getpid())
        ev.save()
        restore_controller_owned_files(ev)
        deactivate_freeze_files(ev)
        _maybe_test_rollback_abort("after_restore")
        ok, out = nginx_test(ev.paths)
        if not ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.save()
            (ev.session_dir / "rollback_nginx_test_failed.log").write_text(out, encoding="utf-8")
            return 3
        _maybe_test_rollback_abort("before_reload")
        reload = nginx_reload(ev.paths)
        record_reload(ev, reload)
        ev.save()
        if not reload.ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.save()
            (ev.session_dir / "rollback_reload_failed.log").write_text(reload.output, encoding="utf-8")
            return 4
        time.sleep(0.4)
        if api_base:
            conv = verify_baseline_convergence(api_base, attempts=10, interval_seconds=0.3)
            if not conv.passed:
                ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
                ev.save()
                (ev.session_dir / "rollback_baseline_verify_failed.json").write_text(
                    json.dumps(asdict(conv), indent=2),
                    encoding="utf-8",
                )
                return 5
        ev.state = FreezeState.BASELINE_RESTORED_VERIFIED
        ev.armed = False
        ev.watchdog_mode = None
        ev.append_lease_audit("rollback_complete", reason=reason)
        ev.save()
        stop_watchdog_process(ev)
        return 0
    except ControllerError as exc:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.save()
        (ev.session_dir / "rollback_error.txt").write_text(str(exc), encoding="utf-8")
        return 2
    except Exception as exc:
        ev = SessionEvidence.load(ev.session_dir, ev.paths)
        ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.save()
        (ev.session_dir / "rollback_error.txt").write_text(
            f"{type(exc).__name__}: {exc}\n",
            encoding="utf-8",
        )
        return 2
    finally:
        release_rollback_lock(lock_fd)


def run_watchdog_once(session_dir: Path, *, api_base: str | None = None) -> int:
    layout = layout_from_env()
    ev = SessionEvidence.load(session_dir, layout)
    write_watchdog_ready(session_dir, pid=os.getpid())
    touch_watchdog_heartbeat(session_dir, pid=os.getpid())
    try:
        should, why = watchdog_should_rollback(ev)
        if not should:
            return 0
        if ev.state == FreezeState.DEACTIVATING or why == "deactivate_abandoned":
            return execute_deactivation(ev, api_base=api_base, reason=why)
        if ev.state == FreezeState.FREEZE_ACTIVE_VERIFIED and why == "freeze_lease_expired":
            ev.append_lease_audit("lease_expired", why=why)
            ev.save()
        return execute_rollback(ev, api_base=api_base, reason=why)
    except Exception as exc:
        (session_dir / "watchdog_error.txt").write_text(
            f"{type(exc).__name__}: {exc}\n",
            encoding="utf-8",
        )
        return 1
