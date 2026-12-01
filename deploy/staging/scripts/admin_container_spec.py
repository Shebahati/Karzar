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


# Preserve effective bind mounts, including Docker --mount entries for which
# HostConfig.Binds is empty. Reject options that this adapter cannot reproduce.
HOME_LAYOUT_SOURCE = "/opt/karzar/state/home-layout"
HOME_LAYOUT_TARGET = "/app/runtime/home-layout"


def _parse_bind(raw: str) -> tuple[str, str, bool]:
    parts = raw.split(":")
    if len(parts) not in (2, 3):
        raise RuntimeError("unsupported bind syntax")
    src, dest = parts[:2]
    opts = set(parts[2].split(",")) if len(parts) == 3 else set()
    if not os.path.isabs(src) or not os.path.isabs(dest) or "," in src or "," in dest:
        raise RuntimeError("invalid bind paths")
    if opts - {"rw", "ro", "rprivate"} or {"rw", "ro"} <= opts:
        raise RuntimeError("unsupported bind options")
    return src, dest, "ro" not in opts


def _effective_binds(row: dict[str, Any]) -> list[str]:
    hc = row.get("HostConfig") or {}
    configured: dict[str, tuple[str, str, bool]] = {}
    for raw in hc.get("Binds") or []:
        entry = _parse_bind(raw)
        if entry[1] in configured:
            raise RuntimeError("duplicate legacy bind destination")
        configured[entry[1]] = entry
    for mount in hc.get("Mounts") or []:
        if mount.get("Type") != "bind" or set(mount) - {
            "Type", "Source", "Target", "ReadOnly", "BindOptions", "Consistency"
        }:
            raise RuntimeError("unsupported structured mount type or options")
        opts = mount.get("BindOptions") or {}
        if set(opts) - {"Propagation"} or opts.get("Propagation", "") not in ("", "rprivate"):
            raise RuntimeError("unsupported structured bind options")
        if mount.get("Consistency") not in (None, "", "default"):
            raise RuntimeError("unsupported bind consistency")
        src, dest = mount.get("Source"), mount.get("Target")
        rw = not mount.get("ReadOnly", False)
        if not isinstance(src, str) or not isinstance(dest, str):
            raise RuntimeError("missing structured bind path")
        entry = _parse_bind(f"{src}:{dest}:{'rw' if rw else 'ro'}")
        if dest in configured:
            raise RuntimeError("duplicate configured mount destination")
        configured[dest] = entry
    actual: dict[str, tuple[str, str, bool]] = {}
    for mount in row.get("Mounts") or []:
        if mount.get("Type") != "bind":
            raise RuntimeError("unsupported effective mount type")
        src, dest, rw = mount.get("Source"), mount.get("Destination"), mount.get("RW")
        if not isinstance(src, str) or not isinstance(dest, str) or not isinstance(rw, bool):
            raise RuntimeError("invalid effective bind")
        if mount.get("Propagation", "") not in ("", "rprivate"):
            raise RuntimeError("unsupported bind propagation")
        if mount.get("Mode", "") not in ("", "rw", "ro", "rw,rprivate", "ro,rprivate", "rprivate"):
            raise RuntimeError("unsupported effective bind mode")
        entry = _parse_bind(f"{src}:{dest}:{'rw' if rw else 'ro'}")
        if dest in actual:
            raise RuntimeError("duplicate effective mount destination")
        if dest in ("/", "/app", "/app/server.js") or dest.startswith(("/app/.next", "/app/node_modules")):
            raise RuntimeError("bind masks application build")
        if src.startswith("/var/lib/postgresql") or ":postgres" in dest:
            raise RuntimeError("ambiguous database bind")
        actual[dest] = entry
    if configured != actual:
        raise RuntimeError("configured and effective mounts disagree")
    return [f"{src}:{dest}:{'rw' if rw else 'ro'}" for src, dest, rw in actual.values()]


def _redundant_volumes_from(row: dict[str, Any]) -> bool:
    """Flatten only redundant inheritance; never drop a unique effective mount.

    Docker resolves --volumes-from at creation. Direct bind configuration must
    already account for every effective mount, including source, target, RW,
    and propagation. Recreating these same binds removes the possibility that
    a source container's later changes introduce unintended mounts.
    """
    refs = (row.get("HostConfig") or {}).get("VolumesFrom")
    if not refs:
        return False
    if not isinstance(refs, list) or not all(isinstance(x, str) and x.strip() for x in refs):
        raise RuntimeError("unsupported VolumesFrom metadata")
    _effective_binds(row)  # proves explicit configuration equals all effective binds
    return True


def require_home_layout(spec: dict[str, Any]) -> None:
    env = spec.get("config", {}).get("env") or []
    shared = [v for v in env if v.startswith("HOME_LAYOUT_SHARED_DIR=")]
    binds = [_parse_bind(b) for b in spec.get("host_config", {}).get("binds") or []]
    target = [b for b in binds if b[1] == HOME_LAYOUT_TARGET or b[0] == HOME_LAYOUT_SOURCE]
    if shared or target:
        if shared != [f"HOME_LAYOUT_SHARED_DIR={HOME_LAYOUT_TARGET}"] or target != [
            (HOME_LAYOUT_SOURCE, HOME_LAYOUT_TARGET, True)
        ]:
            raise RuntimeError("required writable home-layout mount or environment mismatch")


def verify_live_mounts(spec_path: Path, container: str | None = None) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    row = json.loads(subprocess.check_output(
        ["docker", "inspect", container or spec["container_name"]], text=True
    ))[0]
    actual = _effective_binds(row)
    if (row.get("HostConfig") or {}).get("VolumesFrom"):
        raise RuntimeError("recreated admin unexpectedly inherits mounts")
    expected = spec.get("host_config", {}).get("binds") or []
    if sorted(_parse_bind(b) for b in actual) != sorted(_parse_bind(b) for b in expected):
        raise RuntimeError("running admin mounts differ from saved spec")
    require_home_layout({
        "host_config": {"binds": actual},
        "config": {"env": row.get("Config", {}).get("Env") or []},
    })
    expected_options = spec.get("host_config", {}).get("runtime_options") or {}
    actual_options = _host_options(row)
    if actual_options != expected_options:
        fields = sorted(k for k in set(actual_options) | set(expected_options) if actual_options.get(k) != expected_options.get(k))
        raise RuntimeError("running admin host options differ: " + ", ".join(fields))
    print("LIVE_ADMIN_MOUNTS=PASS")
    print("LIVE_ADMIN_HOST_OPTIONS=PASS")


# Reproduce ordinary Docker security/resource/runtime options rather than
# silently discarding them. Only explicit, reviewed fields are serialized.
_RUNTIME_FLAGS = {
    "Memory": "--memory", "MemorySwap": "--memory-swap",
    "MemoryReservation": "--memory-reservation", "MemorySwappiness": "--memory-swappiness",
    "CpuShares": "--cpu-shares", "CpuPeriod": "--cpu-period", "CpuQuota": "--cpu-quota",
    "CpuRealtimePeriod": "--cpu-rt-period", "CpuRealtimeRuntime": "--cpu-rt-runtime",
    "CpusetCpus": "--cpuset-cpus", "CpusetMems": "--cpuset-mems",
    "PidsLimit": "--pids-limit", "ShmSize": "--shm-size",
    "OomScoreAdj": "--oom-score-adj", "CgroupParent": "--cgroup-parent",
    "CgroupnsMode": "--cgroupns", "IpcMode": "--ipc", "PidMode": "--pid",
    "UTSMode": "--uts", "UsernsMode": "--userns", "Runtime": "--runtime",
}
_LIST_FLAGS = {
    "CapAdd": "--cap-add", "CapDrop": "--cap-drop",
    "SecurityOpt": "--security-opt", "ExtraHosts": "--add-host",
    "Dns": "--dns", "DnsOptions": "--dns-option", "DnsSearch": "--dns-search",
    "GroupAdd": "--group-add",
}
_BOOL_FLAGS = {"ReadonlyRootfs": "--read-only", "Init": "--init",
               "OomKillDisable": "--oom-kill-disable"}


def _host_options(row: dict[str, Any]) -> dict[str, Any]:
    hc = row.get("HostConfig") or {}
    _redundant_volumes_from(row)
    # Do not recreate privileged/device-sharing or ambiguous namespace configurations.
    blocked = [key for key in (
        "Privileged", "Devices", "DeviceRequests", "DeviceCgroupRules",
        "Links", "AutoRemove", "PublishAllPorts", "ContainerIDFile",
        "BindsFrom", "StorageOpt", "MaskedPaths", "ReadonlyPaths",
        "BlkioWeight", "BlkioWeightDevice", "BlkioDeviceReadBps", "BlkioDeviceWriteBps",
        "BlkioDeviceReadIOps", "BlkioDeviceWriteIOps", "VolumeDriver",
    ) if hc.get(key)]
    # Docker's standard masked/readonly paths are reproduced automatically;
    # check their parity after creation rather than rejecting standard defaults.
    blocked = [key for key in blocked if key not in ("MaskedPaths", "ReadonlyPaths")]
    for key in ("PidMode", "IpcMode", "UTSMode"):
        if str(hc.get(key) or "").startswith("container:"):
            blocked.append(key)
    if blocked:
        raise RuntimeError("unsupported host options: " + ", ".join(sorted(set(blocked))))
    options = {}
    for key in _RUNTIME_FLAGS:
        value = hc.get(key)
        if key == "MemorySwappiness":
            if value is not None and value != -1:
                options[key] = value
        elif value not in (None, "", 0):
            options[key] = value
    # NanoCpus requires decimal conversion without floating-point rounding.
    if hc.get("NanoCpus"):
        options["NanoCpus"] = hc["NanoCpus"]
    for key in _BOOL_FLAGS:
        if hc.get(key):
            options[key] = True
    for key in _LIST_FLAGS:
        if hc.get(key):
            options[key] = hc[key]
    for key in ("Tmpfs", "Sysctls", "Ulimits"):
        if hc.get(key):
            options[key] = hc[key]
    log = hc.get("LogConfig") or {}
    if log.get("Type"):
        if log["Type"] not in ("json-file", "local", "none") or set(log.get("Config") or {}) - {"max-size", "max-file", "compress", "mode", "max-buffer-size"}:
            raise RuntimeError("unsupported logging driver/options (not persisted)")
        options["LogConfig"] = log
    for key in ("MaskedPaths", "ReadonlyPaths"):
        if hc.get(key):
            options[key] = sorted(hc[key])
    return options


def _runtime_args(options: dict[str, Any]) -> list[str]:
    args: list[str] = []
    for key, flag in _RUNTIME_FLAGS.items():
        if key in options:
            args.extend([flag, str(options[key])])
    if "NanoCpus" in options:
        nano = options["NanoCpus"]
        if type(nano) is not int or nano < 0:
            raise RuntimeError("invalid NanoCpus")
        args.extend(["--cpus", f"{nano // 1000000000}.{nano % 1000000000:09d}"])
    for key, flag in _BOOL_FLAGS.items():
        if options.get(key):
            args.append(flag)
    for key, flag in _LIST_FLAGS.items():
        for value in options.get(key) or []:
            args.extend([flag, str(value)])
    for key, flag, delimiter in (("Tmpfs", "--tmpfs", ":"), ("Sysctls", "--sysctl", "=")):
        for name, value in (options.get(key) or {}).items():
            args.extend([flag, f"{name}{delimiter}{value}"])
    for item in options.get("Ulimits") or []:
        args.extend(["--ulimit", f"{item['Name']}={item['Soft']}:{item['Hard']}"])
    log = options.get("LogConfig") or {}
    if log.get("Type"):
        args.extend(["--log-driver", log["Type"]])
        for name, value in (log.get("Config") or {}).items():
            args.extend(["--log-opt", f"{name}={value}"])
    return args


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
            "binds": _effective_binds(row),
            "volumes_from_normalized": _redundant_volumes_from(row),
            "runtime_options": _host_options(row),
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
            "binds": _effective_binds(row),
            "volumes_from_normalized": _redundant_volumes_from(row),
            "runtime_options": _host_options(row),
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
        retry = (hc.get("restart_policy") or {}).get("MaximumRetryCount", 0)
        policy = f"{restart}:{retry}" if restart == "on-failure" and retry else restart
        argv.extend(["--restart", policy])
    argv.extend(_port_args(hc.get("port_bindings") or {}))
    argv.extend(_runtime_args(hc.get("runtime_options") or {}))
    network_mode = hc.get("network_mode") or "default"
    if network_mode and network_mode not in ("default", "bridge"):
        argv.extend(["--network", network_mode])
    for bind in hc.get("binds") or []:
        src, dest, rw = _parse_bind(bind)
        arg = f"type=bind,source={src},target={dest}" + ("" if rw else ",readonly")
        argv.extend(["--mount", arg])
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
    require_home_layout(spec)
    _runtime_args(hc.get("runtime_options") or {})
    restart = (hc.get("restart_policy") or {}).get("Name") or "no"
    if restart not in ("unless-stopped", "always", "on-failure", "no"):
        raise RuntimeError(f"unsupported restart policy: {restart}")


def rehearse_create(spec_path: Path, image: str, candidate: str) -> None:
    """Create but NEVER start an isolated candidate; verify before any live swap."""
    import re
    if not re.fullmatch(r"karzar_admin_rehearsal_[0-9]+_[0-9]+_(old|new)", candidate):
        raise RuntimeError("invalid rehearsal name")
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    validate_deploy_spec(spec_path)
    live = json.loads(subprocess.check_output(["docker", "inspect", spec["container_name"]], text=True))[0]
    if live.get("Image") != spec["image_id"]:
        raise RuntimeError("live admin changed since capture")
    if sorted(_effective_binds(live)) != sorted(spec["host_config"].get("binds") or []) or _host_options(live) != (spec["host_config"].get("runtime_options") or {}):
        raise RuntimeError("live admin mounts or host options changed since capture")
    argv = build_run_argv(spec, image=image, include_oci_image_labels=False)
    argv = ["docker", "create", "--name", candidate] + argv[5:]
    # Never remove an existing name; only clean the container ID created here.
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    if proc.returncode:
        raise RuntimeError("stopped candidate creation failed (Docker output suppressed)")
    cid = proc.stdout.strip()
    if not re.fullmatch(r"[a-f0-9]{64}", cid):
        raise RuntimeError("unexpected candidate ID; manual inspection required")
    try:
        discrepancies = []
        try:
            verify_live_mounts(spec_path, cid)
        except RuntimeError as exc:
            discrepancies.append(str(exc))
        row = json.loads(subprocess.check_output(["docker", "inspect", cid], text=True))[0]
        if row.get("State", {}).get("Running"):
            raise RuntimeError("rehearsal candidate unexpectedly running")
        hc = row.get("HostConfig") or {}
        expected = spec["host_config"]
        if hc.get("PortBindings") != expected.get("port_bindings") or hc.get("RestartPolicy") != expected.get("restart_policy"):
            discrepancies.append("candidate port/restart policy differs")
        old_mode = expected.get("network_mode") or "default"
        new_mode = hc.get("NetworkMode") or "default"
        if ("bridge" if old_mode == "default" else old_mode) != ("bridge" if new_mode == "default" else new_mode):
            discrepancies.append("candidate network differs")
        # Compare *all* remaining HostConfig fields, not just the ones we know
        # how to serialize. Never print actual values in CI diagnostics.
        ignored = {"Binds", "Mounts", "NetworkMode", "MaskedPaths", "ReadonlyPaths"}
        def normalize(key, value):
            if key == "ConsoleSize" and value in (None, [], [0, 0]):
                return None
            if value is None or value is False or value == "" or value == [] or value == {}:
                return None
            return value
        old_hc = live.get("HostConfig") or {}
        if _redundant_volumes_from(live):
            if hc.get("VolumesFrom"):
                discrepancies.append("candidate unexpectedly inherits mounts")
            # Effective mount parity was independently proved above.
            ignored.add("VolumesFrom")
            print("REDUNDANT_VOLUMES_FROM_NORMALIZED=PASS", flush=True)
        mismatches = sorted(
            key for key in set(old_hc) | set(hc)
            if key not in ignored and normalize(key, old_hc.get(key)) != normalize(key, hc.get(key))
        )
        if mismatches:
            discrepancies.append("candidate full HostConfig mismatch: " + ", ".join(mismatches))
        old_cfg = live.get("Config") or {}
        new_cfg = row.get("Config") or {}
        # Docker create attaches stdout/stderr by default, unlike docker run -d.
        # These client attachment flags are not runtime logging configuration;
        # LogConfig is independently compared above. Actual deployment uses -d.
        config_fields = ("Cmd", "Entrypoint", "User", "WorkingDir", "Healthcheck",
                         "StopSignal", "StopTimeout", "Tty", "OpenStdin", "StdinOnce",
                         "AttachStdin", "Domainname")
        config_mismatches = [key for key in config_fields
                             if normalize(key, old_cfg.get(key)) != normalize(key, new_cfg.get(key))]
        if config_mismatches:
            discrepancies.append("candidate Config mismatch: " + ", ".join(config_mismatches))
        env = row.get("Config", {}).get("Env") or []
        actual_env = dict(x.split("=", 1) for x in env if "=" in x)
        for saved in spec.get("config", {}).get("env") or []:
            key, _, value = _resolve_env(saved).partition("=")
            if actual_env.get(key) != value:
                discrepancies.append("candidate environment mismatch (values omitted)")
        if discrepancies:
            raise RuntimeError("; ".join(sorted(set(discrepancies))))
    finally:
        subprocess.run(["docker", "rm", "-v", cid], check=True, capture_output=True)
    print("ADMIN_STOPPED_CANDIDATE_REHEARSAL=PASS")


def deploy_new(spec_path: Path, new_image: str) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    validate_deploy_spec(spec_path)
    name = spec["container_name"]
    argv = build_run_argv(spec, image=new_image, include_oci_image_labels=False)
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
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
    argv = build_run_argv(spec, image=image_override)
    subprocess.run(["docker", "rm", "-f", name], check=False, capture_output=True)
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
    if cmd == "rehearse-create":
        rehearse_create(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
        return 0
    if cmd == "verify-live-mounts":
        verify_live_mounts(Path(sys.argv[2]))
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
