"""Fail-closed isolation gates for Alembic SEV1 disposable restore rehearsal."""

from __future__ import annotations

import os
import shutil
import socket
import subprocess
import sys

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from scripts.ops.alembic_sev1_pg import PgTarget, RehearsalPgError, psql  # noqa: E402

# CR-011 live plane (owner-attested). Rehearsal MUST NOT target this cluster.
LIVE_PG_SYSTEM_IDENTIFIER = "7664189378775347234"
LIVE_PRIMARY_DATABASE_NAME = "karzar_staging"

FORBIDDEN_CONTAINER_NAME_SUBSTRINGS = (
    "lathe_postgres",
    "karzar_staging",
    "karzar_catalog_staging",
)

FORBIDDEN_DATABASE_NAMES = (
    LIVE_PRIMARY_DATABASE_NAME,
    "karzar_catalog_staging",
    "karzar_gate_f",
    "karzar_scratch",
)

DEFAULT_MIN_DISK_MB = 2048
DEFAULT_MIN_MEM_MB = 512


class RehearsalIsolationError(RehearsalPgError):
    pass


def _int_env(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


def _docker_exec(container: str, *args: str) -> str:
    proc = subprocess.run(
        ["docker", "exec", container, *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RehearsalIsolationError(
            f"docker_exec_failed:{proc.stderr.strip() or proc.stdout.strip()}",
        )
    return (proc.stdout or "").strip()


def _capacity_proof(container: str | None, data_directory: str) -> dict[str, str]:
    min_disk = _int_env("REHEARSAL_MIN_DISK_MB", DEFAULT_MIN_DISK_MB)
    min_mem = _int_env("REHEARSAL_MIN_MEM_MB", DEFAULT_MIN_MEM_MB)
    if container:
        df_out = _docker_exec(container, "df", "-BM", data_directory)
        mem_out = _docker_exec(
            container,
            "sh",
            "-c",
            "awk '/MemAvailable:/ {print $2}' /proc/meminfo",
        )
    else:
        df_proc = subprocess.run(
            ["df", "-BM", data_directory],
            capture_output=True,
            text=True,
            check=False,
        )
        if df_proc.returncode != 0:
            host_path = os.environ.get("REHEARSAL_HOST_DATA_DIRECTORY", "").strip()
            if not host_path:
                raise RehearsalIsolationError(
                    "capacity_check_failed:set_REHEARSAL_HOST_DATA_DIRECTORY_or_REHEARSAL_PG_CONTAINER",
                )
            df_proc = subprocess.run(
                ["df", "-BM", host_path],
                capture_output=True,
                text=True,
                check=False,
            )
        if df_proc.returncode != 0:
            raise RehearsalIsolationError("capacity_df_failed")
        df_out = df_proc.stdout.strip()
        with open("/proc/meminfo", encoding="utf-8") as handle:
            mem_out = ""
            for line in handle:
                if line.startswith("MemAvailable:"):
                    mem_out = line.split()[1]
                    break

    lines = [ln for ln in df_out.splitlines() if ln.strip()]
    if len(lines) < 2:
        raise RehearsalIsolationError("capacity_df_parse_failed")
    parts = lines[-1].split()
    avail_mb = int(parts[3].rstrip("M"))
    if avail_mb < min_disk:
        raise RehearsalIsolationError(f"insufficient_disk_mb:{avail_mb}<{min_disk}")

    mem_kb = int(mem_out or "0")
    mem_mb = mem_kb // 1024
    if mem_mb < min_mem:
        raise RehearsalIsolationError(f"insufficient_mem_mb:{mem_mb}<{min_mem}")

    return {
        "disk_available_mb": str(avail_mb),
        "mem_available_mb": str(mem_mb),
        "min_disk_mb_required": str(min_disk),
        "min_mem_mb_required": str(min_mem),
    }


def _forbidden_databases_present(target: PgTarget) -> list[str]:
    names = ",".join(f"'{name}'" for name in FORBIDDEN_DATABASE_NAMES)
    raw = psql(
        target,
        f"SELECT string_agg(datname, ',') FROM pg_database WHERE datname IN ({names});",
        database="postgres",
    )
    if not raw:
        return []
    return [part for part in raw.split(",") if part]


def _docker_context_proof(container: str) -> dict[str, str]:
    proc = subprocess.run(
        ["docker", "inspect", container, "--format", "{{.Name}}|{{.HostConfig.NetworkMode}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RehearsalIsolationError(f"docker_inspect_failed:{proc.stderr.strip()}")
    name, network = proc.stdout.strip().lstrip("|").split("|", 1)
    return {
        "docker_container": container,
        "docker_container_name": name.lstrip("/"),
        "docker_network_mode": network,
    }


def assert_rehearsal_target_isolated(target: PgTarget) -> dict[str, str]:
    """Verify target is a dedicated disposable instance, not the live cluster."""
    if os.environ.get("REHEARSAL_DEDICATED_PG", "").strip() != "1":
        raise RehearsalIsolationError("missing_REHEARSAL_DEDICATED_PG=1")

    attested = os.environ.get("REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER", "").strip()
    if not attested:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_SYSTEM_IDENTIFIER")

    attested_data_dir = os.environ.get("REHEARSAL_ATTESTED_DATA_DIRECTORY", "").strip()
    if not attested_data_dir:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_DATA_DIRECTORY")

    attested_instance = os.environ.get("REHEARSAL_ATTESTED_INSTANCE_ID", "").strip()
    if not attested_instance:
        raise RehearsalIsolationError("missing_REHEARSAL_ATTESTED_INSTANCE_ID")

    if attested == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("attested_identifier_is_live_plane")

    live_marker = os.environ.get("REHEARSAL_FORBIDDEN_SYSTEM_IDENTIFIER", LIVE_PG_SYSTEM_IDENTIFIER).strip()
    if attested == live_marker:
        raise RehearsalIsolationError("attested_identifier_matches_forbidden_live_marker")

    system_id = psql(
        target,
        "SELECT system_identifier::text FROM pg_control_system();",
        database="postgres",
    )
    if system_id == LIVE_PG_SYSTEM_IDENTIFIER:
        raise RehearsalIsolationError("target_system_identifier_is_live_plane")

    if system_id != attested:
        raise RehearsalIsolationError(
            f"attested_system_identifier_mismatch:attested={attested}:actual={system_id}",
        )

    container_ref = os.environ.get("REHEARSAL_PG_CONTAINER", "").strip()
    if container_ref:
        for needle in FORBIDDEN_CONTAINER_NAME_SUBSTRINGS:
            if needle in container_ref.lower():
                raise RehearsalIsolationError(f"forbidden_rehearsal_container:{container_ref}")

    data_directory = psql(target, "SHOW data_directory;", database="postgres")
    if data_directory.rstrip("/") != attested_data_dir.rstrip("/"):
        raise RehearsalIsolationError(
            f"attested_data_directory_mismatch:attested={attested_data_dir}:actual={data_directory}",
        )

    forbidden_dbs = _forbidden_databases_present(target)
    if forbidden_dbs:
        raise RehearsalIsolationError(
            f"forbidden_database_names_on_target:{','.join(forbidden_dbs)}",
        )

    host = target.host.strip().lower()
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise RehearsalIsolationError(f"rehearsal_target_must_be_localhost:{target.host}")

    capacity = _capacity_proof(container_ref or None, data_directory)
    docker_proof: dict[str, str] = {}
    if container_ref:
        docker_proof = _docker_context_proof(container_ref)

    return {
        "system_identifier": system_id,
        "attested_system_identifier": attested,
        "attested_instance_id": attested_instance,
        "data_directory": data_directory,
        "attested_data_directory": attested_data_dir,
        "host": target.host,
        "port": target.port,
        "workstation_hostname": socket.gethostname(),
        "docker_available": "1" if shutil.which("docker") else "0",
        **capacity,
        **docker_proof,
    }


def main() -> int:
    try:
        target = PgTarget(
            host=os.environ["TARGET_PGHOST"].strip(),
            port=os.environ["TARGET_PGPORT"].strip(),
            user=os.environ["TARGET_PGUSER"].strip(),
            password=os.environ["TARGET_PGPASSWORD"],
            database="postgres",
        )
        proof = assert_rehearsal_target_isolated(target)
        for key, value in proof.items():
            print(f"{key}={value}")
        return 0
    except RehearsalIsolationError as exc:
        print(f"REHEARSAL_ISOLATION_FAILED:{exc}", file=sys.stderr)
        return 2
    except KeyError as exc:
        print(f"REHEARSAL_ISOLATION_FAILED:missing_env:{exc}", file=sys.stderr)
        return 2
    except (ValueError, subprocess.SubprocessError, OSError) as exc:
        print(f"REHEARSAL_ISOLATION_FAILED:{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
