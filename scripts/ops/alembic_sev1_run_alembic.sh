#!/usr/bin/env bash
# Run alembic in disposable rehearsal context (host or docker-network sidecar).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# shellcheck source=alembic_sev1_psql_lib.sh
source "$ROOT/scripts/ops/alembic_sev1_psql_lib.sh"
DB="${1:?database name}"
shift
rehearsal_alembic "$DB" "$@"
