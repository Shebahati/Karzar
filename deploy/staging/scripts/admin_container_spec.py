#!/usr/bin/env python3
"""Capture and restore karzar_admin docker run configuration (secrets redacted)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

INJECT_MARKER = "__INJECT_FROM_HOST__"
SENSITIVE_KEY_PARTS = ("SECRET", "PASSWORD", "TOKEN", "PRIVATE", "KEY")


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


def _redact_env_line(line: str) -> str:
    if "=" not in line:
        return line
    key, _, _val = line.partition("=")
    upper = key.upper()
    if key == "ADMIN_SESSION_SECRET" or any(part in upper for part in SENSITIVE_KEY_PARTS):
        return f"{key}={INJECT_MARKER}"
    return line


def capture(container: str, out_spec: Path) -> None:
    proc = subprocess.run(
        ["docker", "inspect", container],
        check=False,
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"docker inspect failed for {container}")
    row = json.loads(proc.stdout)[0]
    env_lines = [_redact_env_line(e) for e in row.get("Config", {}).get("Env") or []]
    spec = {
        "container_name": container,
        "image_id": row["Image"],
        "image_ref": row.get("Config", {}).get("Image", ""),
        "host_config": {
            "port_bindings": row.get("HostConfig", {}).get("PortBindings") or {},
            "restart_policy": row.get("HostConfig", {}).get("RestartPolicy") or {},
            "binds": row.get("HostConfig", {}).get("Binds") or [],
            "network_mode": row.get("HostConfig", {}).get("NetworkMode") or "default",
        },
        "config": {
            "env": env_lines,
            "labels": row.get("Config", {}).get("Labels") or {},
        },
    }
    _write_secure(out_spec, json.dumps(spec, indent=2, sort_keys=True) + "\n")


def capture_from_fixture(fixture_path: Path, out_spec: Path) -> None:
    row = _load_inspect(fixture_path)
    env_lines = [_redact_env_line(e) for e in row.get("Config", {}).get("Env") or []]
    spec = {
        "container_name": "karzar_admin",
        "image_id": row["Image"],
        "image_ref": row.get("Config", {}).get("Image", ""),
        "host_config": {
            "port_bindings": row.get("HostConfig", {}).get("PortBindings") or {},
            "restart_policy": row.get("HostConfig", {}).get("RestartPolicy") or {},
            "binds": row.get("HostConfig", {}).get("Binds") or [],
            "network_mode": row.get("HostConfig", {}).get("NetworkMode") or "default",
        },
        "config": {"env": env_lines, "labels": row.get("Config", {}).get("Labels") or {}},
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


def _resolve_env(env_line: str) -> str:
    if not env_line.endswith(f"={INJECT_MARKER}"):
        return env_line
    key = env_line.partition("=")[0]
    if key == "ADMIN_SESSION_SECRET":
        value = os.environ.get("ADMIN_SESSION_SECRET")
        if not value:
            raise RuntimeError("missing ADMIN_SESSION_SECRET for deploy/restore")
        return f"{key}={value}"
    raise RuntimeError(f"unresolved inject marker for env key {key}")


def _label_args(labels: dict[str, Any] | None, *, include_oci_image_labels: bool) -> list[str]:
    args: list[str] = []
    for key, val in (labels or {}).items():
        if key.startswith(OCI_IMAGE_LABEL_PREFIX) and not include_oci_image_labels:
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
        argv.extend(["-e", _resolve_env(env)])
    argv.extend(_label_args(cfg.get("labels"), include_oci_image_labels=include_oci_image_labels))
    argv.append(img)
    return argv


def validate_deploy_spec(spec_path: Path) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    name = spec.get("container_name") or ""
    if name != "karzar_admin":
        raise RuntimeError(f"unsupported production container name: {name}")
    hc = spec.get("host_config") or {}
    network_mode = hc.get("network_mode") or "default"
    if network_mode in ("host",) or network_mode.startswith("container:"):
        raise RuntimeError(f"unsupported network_mode for deploy: {network_mode}")
    port_bindings = hc.get("port_bindings") or {}
    prod = port_bindings.get("3001/tcp") or []
    if len(prod) != 1:
        raise RuntimeError("production admin must expose exactly one 3001/tcp binding")
    host_ip = prod[0].get("HostIp") or ""
    host_port = prod[0].get("HostPort") or ""
    if host_ip != "127.0.0.1" or host_port != "3001":
        raise RuntimeError("production admin must bind 127.0.0.1:3001:3001")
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
        print("usage: capture|verify|restore|print-run|validate-deploy|deploy-new|capture-fixture", file=sys.stderr)
        return 2
    cmd = sys.argv[1]
    if cmd == "capture":
        capture(sys.argv[2], Path(sys.argv[3]))
        return 0
    if cmd == "capture-fixture":
        capture_from_fixture(Path(sys.argv[2]), Path(sys.argv[3]))
        return 0
    if cmd == "validate-deploy":
        validate_deploy_spec(Path(sys.argv[2]))
        return 0
    if cmd == "deploy-new":
        deploy_new(Path(sys.argv[2]), sys.argv[3])
        return 0
    if cmd == "print-run-with-image":
        spec = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
        image = sys.argv[3] if len(sys.argv) > 3 else None
        print(" ".join(build_run_argv(spec, image=image, include_oci_image_labels=False)))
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
