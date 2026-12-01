#!/usr/bin/env python3
"""Capture and restore karzar_shop docker run configuration from inspect JSON."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def _load_inspect(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        if not data:
            raise ValueError("empty inspect list")
        return data[0]
    return data


def _write_secure(path: Path, content: str, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.exists():
        os.chmod(path.parent, 0o700)
    tmp = path.with_name(path.name + f".tmp.{os.getpid()}")
    tmp.write_text(content, encoding="utf-8")
    os.chmod(tmp, mode)
    tmp.replace(path)


# The published home layout is durable state, NOT part of the image.
HOME_LAYOUT_SOURCE = "/opt/karzar/state/home-layout"
HOME_LAYOUT_TARGET = "/app/runtime/home-layout"
HOME_LAYOUT_ENV = f"HOME_LAYOUT_SHARED_DIR={HOME_LAYOUT_TARGET}"


def _parse_bind(raw: str) -> tuple[str, str, bool]:
    """Parse Linux Docker -v bind with explicit readonly/readwrite semantics."""
    parts = raw.split(":", 2)
    if len(parts) < 2:
        raise RuntimeError(f"unrecognized mount entry (not source:destination): {raw!r}")
    source, destination = parts[:2]
    if not os.path.isabs(source) or not os.path.isabs(destination):
        raise RuntimeError("only absolute bind mounts are safe for this production release")
    opts = set(parts[2].split(",")) if len(parts) > 2 else set()
    if "ro" in opts and "rw" in opts:
        raise RuntimeError("ambiguous rw/ro bind options")
    return source, destination, "ro" not in opts


def _effective_binds(row: dict[str, Any]) -> list[str]:
    """Resolve Docker's effective .Mounts, not just HostConfig.Binds.

    Docker may record a bind under HostConfig.Mounts while HostConfig.Binds
    is empty. Dropping it would silently lose the published home layout.
    Unknown effective mount types fail closed rather than being dropped.
    """
    raw = row.get("HostConfig", {}).get("Binds") or []
    legacy: dict[str, str] = {}
    for value in raw:
        _src, dest, _rw = _parse_bind(value)
        if dest in legacy:
            raise RuntimeError("duplicate HostConfig.Binds destination")
        legacy[dest] = value

    actual = row.get("Mounts") or []
    if not actual:
        if legacy:
            raise RuntimeError("Docker reported HostConfig.Binds but no effective mounts")
        return []

    resolved: list[str] = []
    visited: set[str] = set()
    for mount in actual:
        if mount.get("Type") != "bind":
            raise RuntimeError("unsupported effective mount type: " + str(mount.get("Type")))
        src, dest = mount.get("Source"), mount.get("Destination")
        rw = mount.get("RW")
        if not isinstance(src, str) or not isinstance(dest, str):
            raise RuntimeError("missing effective mount Source/Destination")
        if not isinstance(rw, bool) or not os.path.isabs(src) or not os.path.isabs(dest):
            raise RuntimeError("invalid or ambiguous effective bind mount")
        if dest in visited:
            raise RuntimeError("duplicate effective mount destination")
        visited.add(dest)
        old = legacy.get(dest)
        if old is not None:
            old_src, old_dest, old_rw = _parse_bind(old)
            if (old_src, old_dest, old_rw) != (src, dest, rw):
                raise RuntimeError("HostConfig.Binds and Mounts disagree")
            resolved.append(old)
        else:
            resolved.append(f"{src}:{dest}:{'rw' if rw else 'ro'}")
    if set(legacy) != visited:
        raise RuntimeError("HostConfig.Binds contains a mount absent from .Mounts")
    return resolved


def require_home_layout(spec: dict[str, Any]) -> None:
    """Fail closed before replacing the shop when the shared layout can be lost."""
    env = spec.get("config", {}).get("env") or []
    shared = [item for item in env if item.startswith("HOME_LAYOUT_SHARED_DIR=")]
    if shared != [HOME_LAYOUT_ENV]:
        raise RuntimeError("required HOME_LAYOUT_SHARED_DIR is missing or unexpected")
    binds = spec.get("host_config", {}).get("binds") or []
    expected = [
        value for value in binds
        if _parse_bind(value)[1] == HOME_LAYOUT_TARGET
    ]
    if len(expected) != 1 or _parse_bind(expected[0]) != (
        HOME_LAYOUT_SOURCE, HOME_LAYOUT_TARGET, False
    ):
        raise RuntimeError("home layout bind is missing or not readonly")
    if any(_parse_bind(b)[0] == HOME_LAYOUT_SOURCE and
           _parse_bind(b)[1] != HOME_LAYOUT_TARGET for b in binds):
        raise RuntimeError("home layout source mounted elsewhere")


def verify_live_layout(spec: dict[str, Any], container: str) -> None:
    """Assert the newly running container still has the exact effective bind."""
    require_home_layout(spec)
    result = subprocess.run(
        ["docker", "inspect", container], check=True, capture_output=True, text=True,
    )
    row = json.loads(result.stdout)[0]
    mounts = row.get("Mounts") or []
    target = [m for m in mounts if m.get("Destination") == HOME_LAYOUT_TARGET]
    if len(target) != 1 or (
        target[0].get("Type"), target[0].get("Source"), target[0].get("RW")
    ) != ("bind", HOME_LAYOUT_SOURCE, False):
        raise RuntimeError("running shop lost required readonly home layout mount")
    actual_env = row.get("Config", {}).get("Env") or []
    if [v for v in actual_env if v.startswith("HOME_LAYOUT_SHARED_DIR=")] != [HOME_LAYOUT_ENV]:
        raise RuntimeError("running shop lost required home layout environment")


def capture(container: str, out_spec: Path, out_full: Path | None = None) -> None:
    proc = subprocess.run(
        ["docker", "inspect", container],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"docker inspect failed for {container}")
    raw = proc.stdout
    if out_full is not None:
        _write_secure(out_full, raw)
    row = json.loads(raw)[0]
    spec = {
        "container_name": container,
        "image_id": row["Image"],
        "image_ref": row.get("Config", {}).get("Image", ""),
        "host_config": {
            "port_bindings": row.get("HostConfig", {}).get("PortBindings") or {},
            "restart_policy": row.get("HostConfig", {}).get("RestartPolicy") or {},
            "binds": _effective_binds(row),
            "network_mode": row.get("HostConfig", {}).get("NetworkMode") or "default",
        },
        "config": {
            "env": row.get("Config", {}).get("Env") or [],
            "labels": row.get("Config", {}).get("Labels") or {},
        },
    }
    _write_secure(out_spec, json.dumps(spec, indent=2, sort_keys=True) + "\n")


def _port_args(port_bindings: dict[str, Any]) -> list[str]:
    args: list[str] = []
    for container_port, hosts in (port_bindings or {}).items():
        if not hosts:
            continue
        host = hosts[0]
        host_ip = host.get("HostIp") or ""
        host_port = host.get("HostPort") or ""
        publish = container_port.split("/")[0]
        mapping = f"{host_ip}:{host_port}" if host_ip else host_port
        args.extend(["-p", f"{mapping}:{publish}"])
    return args


OCI_IMAGE_LABEL_PREFIX = "org.opencontainers.image."


def _label_args(
    labels: dict[str, Any] | None, *, include_oci_image_labels: bool
) -> list[str]:
    args: list[str] = []
    for key, val in (labels or {}).items():
        if key.startswith(OCI_IMAGE_LABEL_PREFIX):
            if not include_oci_image_labels:
                continue
        args.extend(["--label", f"{key}={val}"])
    return args


def build_run_argv(
    spec: dict[str, Any],
    image: str | None = None,
    *,
    include_oci_image_labels: bool = True,
) -> list[str]:
    name = spec["container_name"]
    img = image or spec["image_id"]
    hc = spec.get("host_config") or {}
    cfg = spec.get("config") or {}
    argv = ["docker", "run", "-d", "--name", name]
    restart = (hc.get("restart_policy") or {}).get("Name") or ""
    if restart and restart != "no":
        argv.extend(["--restart", restart])
    argv.extend(_port_args(hc.get("port_bindings") or {}))
    network_mode = hc.get("network_mode") or "default"
    if network_mode and network_mode not in ("default", "bridge"):
        argv.extend(["--network", network_mode])
    for bind in hc.get("binds") or []:
        argv.extend(["-v", bind])
    for env in cfg.get("env") or []:
        argv.extend(["-e", env])
    argv.extend(_label_args(cfg.get("labels"), include_oci_image_labels=include_oci_image_labels))
    argv.append(img)
    return argv


def validate_deploy_spec(spec_path: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    name = spec.get("container_name") or ""
    if name != "karzar_shop":
        raise RuntimeError(f"unsupported production container name: {name}")
    hc = spec.get("host_config") or {}
    network_mode = hc.get("network_mode") or "default"
    if network_mode == "host" or network_mode.startswith("container:"):
        raise RuntimeError(f"unsupported network_mode for deploy: {network_mode}")
    port_bindings = hc.get("port_bindings") or {}
    prod = port_bindings.get("3000/tcp") or []
    if len(prod) != 1:
        raise RuntimeError("production shop must expose exactly one 3000/tcp binding")
    host_ip = prod[0].get("HostIp") or ""
    host_port = prod[0].get("HostPort") or ""
    if host_ip != "127.0.0.1" or host_port != "3000":
        raise RuntimeError("production shop must bind 127.0.0.1:3000:3000")
    for bind in hc.get("binds") or []:
        if bind.startswith("/var/lib/postgresql") or ":postgres" in bind:
            raise RuntimeError("ambiguous bind references database path")
    restart = (hc.get("restart_policy") or {}).get("Name") or "no"
    if restart not in ("unless-stopped", "always", "on-failure", "no"):
        raise RuntimeError(f"unsupported restart policy: {restart}")


def deploy_new(spec_path: Path, new_image: str) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    validate_deploy_spec(spec_path)
    name = spec["container_name"]
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
    argv = build_run_argv(spec, image=new_image, include_oci_image_labels=False)
    proc = subprocess.run(argv, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "docker run deploy-new failed")


def verify_prerequisites(spec_path: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    image_id = spec.get("image_id") or ""
    if not image_id:
        raise RuntimeError("missing image_id in run spec")
    proc = subprocess.run(
        ["docker", "image", "inspect", image_id],
        check=False,
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"rollback image not available: {image_id}")


def restore(spec_path: Path, image_override: str | None = None) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    name = spec["container_name"]
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
    argv = build_run_argv(spec, image=image_override)
    proc = subprocess.run(argv, check=False, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or "docker run restore failed")


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: capture|verify|restore|print-run", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "capture":
        capture(sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4]) if len(sys.argv) > 4 else None)
        return 0
    if cmd == "validate-deploy":
        validate_deploy_spec(Path(sys.argv[2]))
        return 0
    if cmd == "require-home-layout":
        spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        require_home_layout(spec)
        return 0
    if cmd == "verify-live-layout":
        spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        verify_live_layout(spec, sys.argv[3])
        return 0
    if cmd == "deploy-new":
        deploy_new(Path(sys.argv[2]), sys.argv[3])
        return 0
    if cmd == "print-run-with-image":
        spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        image = sys.argv[3] if len(sys.argv) > 3 else None
        print(
            " ".join(
                build_run_argv(
                    spec, image=image, include_oci_image_labels=False
                )
            )
        )
        return 0
    if cmd == "verify":
        verify_prerequisites(Path(sys.argv[2]))
        return 0
    if cmd == "restore":
        restore(Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None)
        return 0
    if cmd == "print-run":
        spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        print(" ".join(build_run_argv(spec)))
        return 0
    print(f"unknown command: {cmd}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
