"""Read-only RBAC release evidence. No deploy, migration, image load or DB writes."""

import json
import os
import pwd
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = "Shebahati/Karzar"
LIVE_DB = "karzar_staging"
# The established Admin-only deployment attests the same live cluster.
LIVE_SID = "7664189378775347234"
TARGET = "rbac02role01"
PREDECESSOR = "f03dec26img1"
IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
REVISION = re.compile(r"[0-9a-f]{40}")
SCHEMA_REVISION = re.compile(r"[a-zA-Z0-9_]{1,32}")
CONTAINERS = ("lathe_api", "lathe_postgres", "lathe_redis", "karzar_admin", "karzar_shop")

# psql is run with -X, ON_ERROR_STOP, read-only session defaults and bounded locks.
# Only system metadata is selected; no users/orders or other business rows.
DB_SQL = """
BEGIN READ ONLY;
SELECT json_build_object(
    'database', current_database(),
    'system_id', (SELECT system_identifier::text FROM pg_control_system()),
    'heads', (SELECT coalesce(json_agg(version_num ORDER BY version_num), '[]'::json)
              FROM alembic_version),
    'catalog_role', EXISTS (
        SELECT 1 FROM pg_enum e JOIN pg_type t ON t.oid = e.enumtypid
        WHERE t.typname = 'userrole' AND e.enumlabel = 'catalog_manager'
          AND pg_type_is_visible(t.oid)
    ),
    'read_only', current_setting('transaction_read_only') = 'on'
);
ROLLBACK;
"""


class PreflightError(Exception):
    """Only predefined labels, never subprocess output or raw config."""


def require(condition: bool, label: str) -> None:
    print(f"{label}={'PASS' if condition else 'FAIL'}", flush=True)
    if not condition:
        raise PreflightError(label)


def run_read(args: list[str], purpose: str, stdin: str | None = None) -> str:
    try:
        # Keep raw inspect/psql output in memory only, and never leak stderr.
        result = subprocess.run(
            args, input=stdin, text=True, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=True, timeout=30,
        )
        return result.stdout.strip()
    except (subprocess.SubprocessError, OSError):
        raise PreflightError(purpose) from None


def inspect(container: str) -> dict:
    try:
        rows = json.loads(run_read(["docker", "inspect", "--type", "container", container], "container_inspect"))
        if not isinstance(rows, list) or len(rows) != 1 or rows[0].get("Name") != "/" + container:
            raise PreflightError("container_identity")
        return rows[0]
    except (ValueError, KeyError, TypeError):
        raise PreflightError("container_inspect_format") from None


def env_map(row: dict) -> dict[str, str]:
    return dict(item.split("=", 1) for item in row["Config"].get("Env", []) if "=" in item)


def role_flag(value: str | None) -> str:
    if value is None:
        return "DEFAULT_OFF"
    normalized = value.strip().lower()
    if normalized in ("false", "0", "no", "off"):
        return "OFF"
    if normalized in ("true", "1", "yes", "on"):
        return "ON"
    return "UNKNOWN"


def schema_status(heads: list[str], role_present: bool) -> str:
    if heads == [TARGET] and role_present:
        return "TARGET_PRESENT"
    if heads == [PREDECESSOR] and not role_present:
        return "ROLE_MIGRATION_REQUIRED"
    return "REQUIRES_SCHEMA_REVIEW"


def verify_image(row: dict, label: str) -> None:
    image_id = row.get("Image", "")
    require(bool(IMAGE_ID.fullmatch(image_id)), label + "_IMMUTABLE_ID")
    output = run_read(
        ["docker", "image", "inspect", "--format", "{{.Id}}", image_id],
        label + "_image_inspect",
    )
    require(output == image_id, label + "_CURRENT_IMAGE_PRESENT")
    print(f"{label}_IMAGE_ID={image_id}")
    revision = (row["Config"].get("Labels") or {}).get("org.opencontainers.image.revision", "")
    print(f"{label}_REVISION={revision if REVISION.fullmatch(revision) else 'UNKNOWN'}")


def db_metadata() -> dict:
    # Shell is a constant program; credentials remain inside the existing DB container.
    command = (
        'PGOPTIONS="-c default_transaction_read_only=on -c statement_timeout=5000 '
        '-c lock_timeout=1500" psql -X -qAt -v ON_ERROR_STOP=1 '
        '-U "$POSTGRES_USER" -d "$POSTGRES_DB"'
    )
    try:
        result = json.loads(run_read(
            ["docker", "exec", "-i", "lathe_postgres", "sh", "-c", command],
            "database_metadata", DB_SQL,
        ))
        if not isinstance(result, dict):
            raise PreflightError("database_metadata_format")
        return result
    except ValueError:
        raise PreflightError("database_metadata_format") from None


def check_backup_evidence() -> str:
    # Local-only mtime evidence; not backup integrity or an offsite restore test.
    try:
        now = time.time()
        files = [
            p.stat().st_mtime for p in Path("/opt/karzar/Karzar/backups").glob("karzar_*.sql.gz")
            if p.is_file() and not p.is_symlink() and p.stat().st_size > 0
        ]
        if files and 0 <= now - max(files) <= 36 * 3600:
            return "LOCAL_DUMP_WITHIN_36H"
    except OSError:
        pass
    return "MISSING_STALE_OR_UNREADABLE"


def guard() -> None:
    require(
        os.getenv("GITHUB_ACTIONS") == "true"
        and os.getenv("RUNNER_ENVIRONMENT") == "self-hosted"
        and os.getenv("GITHUB_EVENT_NAME") == "workflow_dispatch"
        and os.getenv("GITHUB_REPOSITORY") == REPO
        and os.getenv("GITHUB_REF") == "refs/heads/main"
        and bool(REVISION.fullmatch(os.getenv("GITHUB_SHA", "")))
        and os.getenv("EXPECTED_SHA") == os.getenv("GITHUB_SHA")
        and pwd.getpwuid(os.getuid()).pw_name == "github-runner",
        "MANUAL_MAIN_RUNNER_GUARD",
    )


def main() -> None:
    guard()
    rows = {name: inspect(name) for name in CONTAINERS}
    for name, row in rows.items():
        state = row["State"]
        require(state.get("Running") is True, name + "_RUNNING")
        health = (state.get("Health") or {}).get("Status", "none")
        print(f"{name}_HEALTH={health if health in ('healthy', 'unhealthy', 'starting', 'none') else 'UNKNOWN'}")
    api, db, admin, shop = (rows[name] for name in ("lathe_api", "lathe_postgres", "karzar_admin", "karzar_shop"))
    labels = api["Config"].get("Labels") or {}
    db_labels = db["Config"].get("Labels") or {}
    project = labels.get("com.docker.compose.project")
    require(bool(project) and labels.get("com.docker.compose.service") == "app"
            and db_labels.get("com.docker.compose.project") == project
            and db_labels.get("com.docker.compose.service") == "db", "LIVE_COMPOSE_IDENTITY")
    print("API_COMPOSE_PROJECT=" + (project if re.fullmatch(r"[a-zA-Z0-9_-]+", project) else "REDACTED"))
    api_env = env_map(api)
    db_env = env_map(db)
    require(api_env.get("POSTGRES_DB") == db_env.get("POSTGRES_DB") == LIVE_DB, "DB_NAME_MATCH")
    api_networks = api["NetworkSettings"]["Networks"]
    db_networks = db["NetworkSettings"]["Networks"]
    shared = api_networks.keys() & db_networks.keys()
    require(any(api_env.get("POSTGRES_SERVER") in (
        ["lathe_postgres"] + (db_networks[name].get("Aliases") or [])
    ) for name in shared), "DB_NETWORK_ALIAS_MATCH")
    require(api_env.get("APP_ENV") in ("staging", "production")
            and api_env.get("KARZAR_DATA_PLANE", "live") == "live", "LIVE_DATA_PLANE")
    print("CATALOG_MANAGER_FLAG=" + role_flag(api_env.get("CATALOG_MANAGER_ENABLED")))
    require(role_flag(api_env.get("CATALOG_MANAGER_ENABLED")) in ("DEFAULT_OFF", "OFF"), "ROLE_STILL_OFF")
    print("API_RUN_MIGRATIONS_SETTING=" + role_flag(api_env.get("RUN_MIGRATIONS")))

    metadata = db_metadata()
    require(metadata.get("read_only") is True and metadata.get("database") == LIVE_DB
            and metadata.get("system_id") == LIVE_SID, "DB_READ_ONLY_CLUSTER_IDENTITY")
    heads = metadata.get("heads")
    require(isinstance(heads, list) and all(isinstance(h, str) and SCHEMA_REVISION.fullmatch(h) for h in heads)
            and isinstance(metadata.get("catalog_role"), bool), "SCHEMA_METADATA_VALID")
    print("ALEMBIC_HEADS=" + ",".join(heads))
    print("CATALOG_ROLE_ENUM=" + ("PRESENT" if metadata["catalog_role"] else "ABSENT"))
    print("SCHEMA_STATUS=" + schema_status(heads, metadata["catalog_role"]))

    verify_image(api, "API")
    verify_image(admin, "ADMIN")
    shared_dir = env_map(admin).get("HOME_LAYOUT_SHARED_DIR")
    admin_mount = next((m for m in admin.get("Mounts", []) if m.get("Destination") == shared_dir), None)
    # Never print host source paths or environment values.
    require(bool(shared_dir and admin_mount and admin_mount.get("RW")
                 and any(m.get("Source") == admin_mount.get("Source") for m in shop.get("Mounts", []))),
            "SHARED_HOME_LAYOUT_MOUNT_PRESENT")
    print("ROOT_FREE_GIB=" + str(shutil.disk_usage("/").free // (1024 ** 3)))
    print("LOCAL_DB_BACKUP_EVIDENCE=" + check_backup_evidence())
    ready = run_read([
        "docker", "exec", "lathe_api", "curl", "--max-time", "10",
        "-fsS", "-o", "/dev/null", "-w", "%{http_code}",
        "-H", "Host: api.karzartools.com", "-H", "X-Forwarded-Proto: https",
        "http://127.0.0.1:8000/ready",
    ], "api_readiness")
    require(ready == "200", "API_READY")
    print("ROLLBACK_COMPATIBILITY=NOT_TESTED")
    print("OFFSITE_RESTORE=NOT_TESTED")
    print("RELEASE_AUTHORIZATION=NOT_GRANTED")
    print("READ_ONLY_EVIDENCE=COLLECTED")


def selftest() -> None:
    assert role_flag(None) == "DEFAULT_OFF"
    assert role_flag("false") == "OFF"
    assert role_flag("True") == "ON"
    assert role_flag("unexpected") == "UNKNOWN"
    assert schema_status([TARGET], True) == "TARGET_PRESENT"
    assert schema_status([PREDECESSOR], False) == "ROLE_MIGRATION_REQUIRED"
    assert schema_status([TARGET], False) == "REQUIRES_SCHEMA_REVIEW"
    assert schema_status([TARGET, PREDECESSOR], True) == "REQUIRES_SCHEMA_REVIEW"
    assert "BEGIN READ ONLY;" in DB_SQL and "ROLLBACK;" in DB_SQL
    print("RBAC_PREFLIGHT_SELFTEST=PASS (pure checks only)")


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--selftest"]:
            selftest()
        elif not sys.argv[1:]:
            main()
        else:
            raise PreflightError("unexpected_arguments")
    except (PreflightError, KeyError, TypeError, ValueError, OSError) as exc:
        # Never stringify a raw exception that could contain an environment value.
        print("READ_ONLY_EVIDENCE=BLOCKED " + (str(exc) if isinstance(exc, PreflightError) else type(exc).__name__))
        sys.exit(1)
