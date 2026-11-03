#!/usr/bin/env python3
"""Capture and restore karzar_shop docker run configuration from inspect JSON."""
from __future__ import annotations

import json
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
        out_full.write_text(raw, encoding="utf-8")
    row = json.loads(raw)[0]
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
            "env": row.get("Config", {}).get("Env") or [],
            "labels": row.get("Config", {}).get("Labels") or {},
        },
    }
    out_spec.write_text(json.dumps(spec, indent=2, sort_keys=True) + "\n", encoding="utf-8")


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


def build_run_argv(spec: dict[str, Any], image: str | None = None) -> list[str]:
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
    for key, val in (cfg.get("labels") or {}).items():
        if key.startswith("org.opencontainers.image."):
            argv.extend(["--label", f"{key}={val}"])
    argv.append(img)
    return argv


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
