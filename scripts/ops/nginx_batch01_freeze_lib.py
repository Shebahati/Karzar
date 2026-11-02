"""Nginx Batch 01 product-image writer freeze — library (no production side effects on import)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

FREEZE_MARKER_PREFIX = "karzar-batch01-freeze generation="

# Production paths (overridden in isolated tests via env KARZAR_NGINX_FREEZE_ROOT).
DEFAULT_PRODUCTION_PATHS = {
    "nginx_binary": "/usr/sbin/nginx",
    "sites_enabled_karzar": "/etc/nginx/sites-enabled/karzar",
    "maps_conf": "/etc/nginx/conf.d/karzar-batch01-freeze.maps.conf",
    "server_snippet": "/etc/nginx/snippets/karzar-batch01-freeze-if.conf",
    "sessions_root": "/var/lib/karzar/nginx-freeze-sessions",
    "watchdog_unit_prefix": "karzar-nginx-freeze-watchdog",
}

PRODUCTION_MUTATION_ENV = "KARZAR_ALLOW_PRODUCTION_NGINX_MUTATION"
ISOLATED_ROOT_ENV = "KARZAR_NGINX_FREEZE_ISOLATED_ROOT"

MAP_VAR_URI = "karzar_uri_is_product_images"
MAP_VAR_METHOD = "karzar_method_is_mutating"
MAP_VAR_FLAG = "karzar_freeze_product_image_writes"


class FreezeState(str, Enum):
    BASELINE_VERIFIED = "BASELINE_VERIFIED"
    BACKUP_VERIFIED = "BACKUP_VERIFIED"
    FREEZE_PREPARED = "FREEZE_PREPARED"
    FREEZE_ACTIVATING = "FREEZE_ACTIVATING"
    FREEZE_ACTIVE_VERIFIED = "FREEZE_ACTIVE_VERIFIED"
    FREEZE_VERIFICATION_FAILED = "FREEZE_VERIFICATION_FAILED"
    ROLLBACK_REQUESTED = "ROLLBACK_REQUESTED"
    ROLLBACK_IN_PROGRESS = "ROLLBACK_IN_PROGRESS"
    BASELINE_RESTORED_VERIFIED = "BASELINE_RESTORED_VERIFIED"
    MANUAL_RECOVERY_REQUIRED = "MANUAL_RECOVERY_REQUIRED"


class ControllerError(Exception):
    """Operational failure with exit code hint."""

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
        if self.root:
            return self.root
        return Path("/")


def layout_from_env() -> PathLayout:
    isolated = os.environ.get(ISOLATED_ROOT_ENV, "").strip()
    if isolated:
        return PathLayout(root=Path(isolated))
    return PathLayout()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def assert_production_mutation_allowed() -> None:
    if os.environ.get(ISOLATED_ROOT_ENV):
        return
    if os.environ.get(PRODUCTION_MUTATION_ENV) != "1":
        raise ControllerError(
            f"Refusing production nginx mutation without {PRODUCTION_MUTATION_ENV}=1",
            exit_code=2,
        )


def render_maps_conf(*, generation_id: str, active: bool) -> str:
    """HTTP-context maps. When inactive, flag map is always 0."""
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
    if sites.exists():
        content = sites.read_text(encoding="utf-8", errors="replace")
        if "karzar-batch01-freeze-if.conf" not in content:
            issues.append(
                "sites-enabled/karzar missing include for karzar-batch01-freeze-if.conf "
                "(one-time include required in api.karzartools.com:443 server block)"
            )
    return issues


def atomic_write(path: Path, content: str, *, mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.chmod(tmp, mode)
    os.replace(tmp, path)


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
) -> tuple[bool, str]:
    url = f"{api_base.rstrip('/')}{path}"
    code, body, _headers = http_probe(url, method="POST", body=b"{}")
    marker = f"{FREEZE_MARKER_PREFIX}{generation_id}".encode()
    if code == 503 and marker in body:
        return True, f"frozen code=503 marker_ok path={path}"
    return False, f"expected 503+marker path={path} code={code} body={body[:160]!r}"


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
    paths: list[str] | None = None,
) -> ConvergenceResult:
    paths = paths or [
        "/api/v1/products/4140/images",
        "/api/v1/products/4140/images/",
        "/api/v1/products/4140/images/1/primary",
        "/api/v1/products/4140/images/reorder",
    ]
    failures: list[str] = []
    successes = 0
    for attempt in range(attempts):
        for path in paths:
            ok, detail = verify_freeze_blocked(
                api_base, generation_id=generation_id, path=path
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
    return ConvergenceResult(successes=successes, attempts=attempts * len(paths) + attempts, failures=failures)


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
    nginx = layout.nginx_binary()
    prefix = layout.nginx_prefix()
    cmd = [str(nginx), "-t", "-p", str(prefix), "-c", str(layout.nginx_conf())]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    output = (proc.stdout or "") + (proc.stderr or "")
    return proc.returncode == 0, output.strip()


def nginx_reload(layout: PathLayout) -> tuple[bool, str]:
    nginx = layout.nginx_binary()
    prefix = layout.nginx_prefix()
    cmd = [str(nginx), "-s", "reload", "-p", str(prefix), "-c", str(layout.nginx_conf())]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if layout.root:
        return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")
    proc = subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True)
    return proc.returncode == 0, (proc.stdout or "") + (proc.stderr or "")


@dataclass
class SessionEvidence:
    session_id: str
    generation_id: str
    state: FreezeState
    paths: PathLayout
    session_dir: Path
    files: dict[str, str] = field(default_factory=dict)
    controller_pid: int = field(default_factory=os.getpid)
    armed: bool = False
    watchdog_pid: int | None = None

    def state_path(self) -> Path:
        return self.session_dir / "state.json"

    def save(self) -> None:
        payload = {
            "session_id": self.session_id,
            "generation_id": self.generation_id,
            "state": self.state.value,
            "files": self.files,
            "controller_pid": self.controller_pid,
            "armed": self.armed,
            "watchdog_pid": self.watchdog_pid,
            "updated_at": time.time(),
        }
        atomic_write(self.state_path(), json.dumps(payload, indent=2, sort_keys=True) + "\n")

    @classmethod
    def load(cls, session_dir: Path, layout: PathLayout) -> SessionEvidence:
        data = json.loads(session_dir.joinpath("state.json").read_text(encoding="utf-8"))
        ev = cls(
            session_id=data["session_id"],
            generation_id=data["generation_id"],
            state=FreezeState(data["state"]),
            paths=layout,
            session_dir=session_dir,
            files=data.get("files", {}),
            controller_pid=int(data.get("controller_pid", 0)),
            armed=bool(data.get("armed", False)),
            watchdog_pid=data.get("watchdog_pid"),
        )
        return ev


def create_session_backup(layout: PathLayout, *, session_id: str | None = None) -> SessionEvidence:
    session_id = session_id or time.strftime("%Y%m%d_%H%M%S_") + uuid.uuid4().hex[:8]
    generation_id = uuid.uuid4().hex[:12]
    session_dir = layout.sessions_root() / session_id
    backup_dir = session_dir / "baseline"
    backup_dir.mkdir(parents=True, exist_ok=True)
    files: dict[str, str] = {}
    for label, path in (
        ("sites_karzar", layout.sites_karzar()),
        ("maps_conf", layout.maps_conf()),
        ("server_snippet", layout.server_snippet()),
    ):
        if path.exists():
            dest = backup_dir / f"{label}.bak"
            shutil.copy2(path, dest)
            files[label] = sha256_file(dest)
        else:
            files[label] = "ABSENT"
    ev = SessionEvidence(
        session_id=session_id,
        generation_id=generation_id,
        state=FreezeState.BACKUP_VERIFIED,
        paths=layout,
        session_dir=session_dir,
        files=files,
    )
    ev.save()
    return ev


def restore_session_backup(ev: SessionEvidence) -> None:
    backup_dir = ev.session_dir / "baseline"
    mapping = {
        "sites_karzar": ev.paths.sites_karzar(),
        "maps_conf": ev.paths.maps_conf(),
        "server_snippet": ev.paths.server_snippet(),
    }
    for label, target in mapping.items():
        src = backup_dir / f"{label}.bak"
        digest_expected = ev.files.get(label)
        if digest_expected == "ABSENT":
            if target.exists():
                target.unlink()
            continue
        if not src.exists():
            raise ControllerError(f"missing backup {src}")
        if sha256_file(src) != digest_expected:
            raise ControllerError(f"backup checksum mismatch for {label}")
        atomic_write(target, src.read_text(encoding="utf-8"))


def activate_freeze_files(ev: SessionEvidence) -> None:
    atomic_write(
        ev.paths.maps_conf(),
        render_maps_conf(generation_id=ev.generation_id, active=True),
    )
    atomic_write(
        ev.paths.server_snippet(),
        render_server_if_snippet(generation_id=ev.generation_id, active=True),
    )


def deactivate_freeze_files(ev: SessionEvidence) -> None:
    if ev.paths.maps_conf().exists():
        ev.paths.maps_conf().unlink()
    atomic_write(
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


def run_watchdog_once(session_dir: Path, *, api_base: str | None = None) -> int:
    layout = layout_from_env()
    ev = SessionEvidence.load(session_dir, layout)
    if not ev.armed:
        return 0
    controller_dead = not pid_alive(ev.controller_pid)
    rollback_states = {
        FreezeState.FREEZE_VERIFICATION_FAILED,
        FreezeState.ROLLBACK_REQUESTED,
        FreezeState.FREEZE_ACTIVATING,
        FreezeState.FREEZE_PREPARED,
    }
    needs_rollback = ev.armed and (
        ev.state in rollback_states
        or (controller_dead and ev.state != FreezeState.FREEZE_ACTIVE_VERIFIED)
    )
    if not needs_rollback:
        return 0
    ev.state = FreezeState.ROLLBACK_IN_PROGRESS
    ev.save()
    try:
        restore_session_backup(ev)
        deactivate_freeze_files(ev)
        ok, out = nginx_test(layout)
        if not ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.save()
            (session_dir / "watchdog_nginx_test_failed.log").write_text(out, encoding="utf-8")
            return 3
        ok, out = nginx_reload(layout)
        if not ok:
            ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
            ev.save()
            (session_dir / "watchdog_reload_failed.log").write_text(out, encoding="utf-8")
            return 4
        time.sleep(0.4)
        if api_base:
            conv = verify_baseline_convergence(api_base, attempts=10, interval_seconds=0.3)
            if not conv.passed:
                ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
                ev.save()
                (session_dir / "watchdog_baseline_verify_failed.json").write_text(
                    json.dumps(asdict(conv), indent=2),
                    encoding="utf-8",
                )
                return 5
        ev.state = FreezeState.BASELINE_RESTORED_VERIFIED
        ev.armed = False
        ev.save()
        return 0
    except ControllerError as exc:
        ev.state = FreezeState.MANUAL_RECOVERY_REQUIRED
        ev.save()
        (session_dir / "watchdog_error.txt").write_text(str(exc), encoding="utf-8")
        return 2
