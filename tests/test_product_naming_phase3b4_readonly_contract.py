"""Static safety and historical identity checks for the Phase 3B4 psql probe.

These tests never connect to a database and never authorize production APPLY.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SQL_PATH = ROOT / "scripts/ops/product_naming_phase3b4_readonly.sql"
HISTORICAL_44 = (
    ROOT / "audit/product-naming-phase3b3a-runtime-contract/"
    "PHASE3B3A_REASSIGNMENT_FACT_GATE.csv"
)
PREVIOUS_47 = ROOT / "audit/product-naming-phase2f-real-apply/RECOVERY_TARGETS.csv"


def _sql() -> str:
    return SQL_PATH.read_text(encoding="utf-8")


def test_live_readonly_and_identity_gates_are_present() -> None:
    sql = _sql()
    assert r"\set ON_ERROR_STOP on" in sql
    assert "BEGIN TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY;" in sql
    assert "current_database() = 'karzar_staging'" in sql
    assert "current_setting('transaction_read_only') = 'on'" in sql
    assert "environment_identity WHERE id = 1" in sql
    assert "SELECT system_identifier::text FROM pg_control_system()" in sql
    assert "7664189378775347234" in sql
    assert r"AS identity_gate_ok \gset" in sql
    assert r"\if :identity_gate_ok" in sql
    assert r"\else" in sql
    assert r"\quit" in sql
    assert sql.rstrip().endswith("-- END: no writes and no persistent transaction changes.")
    assert "ROLLBACK;" in sql


def test_no_mutating_statements_appear_in_sql() -> None:
    # The SQL is SELECT-only; guard against accidental write additions.
    statements = []
    for raw_line in _sql().splitlines():
        clean = raw_line.split("--", 1)[0]
        # A conservative static check, not a substitute for SQL / data-plane review.
        clean = re.sub(r"'(?:''|[^'])*'", "''", clean)
        statements.append(clean)
    body = "\n".join(statements)
    forbidden = re.compile(
        r"\b(?:INSERT|UPDATE|DELETE|MERGE|TRUNCATE|ALTER|CREATE|DROP|"
        r"GRANT|REVOKE|COPY|DO|CALL|EXECUTE|VACUUM|ANALYZE)\b",
        flags=re.IGNORECASE,
    )
    assert not forbidden.search(body)
    assert "SELECT" in body.upper()


def test_exact_44_frozen_product_ids_match_historical_fact_gate() -> None:
    with HISTORICAL_44.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = {int(row["product_id"]) for row in rows}
    assert len(rows) == len(expected) == 44

    # In the SQL the four historical tuple columns are
    # (product_id, manufacturer_code, old_PT, target_PT).
    seen = {
        int(match)
        for match in re.findall(
            r"(?m)^  \((\d+), '[^']+', '[^']+', '[^']+'\),?$", _sql()
        )
    }
    assert seen == expected


def test_exact_47_prior_applied_names_excluded_from_preview() -> None:
    with PREVIOUS_47.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    expected = {int(row["product_id"]) for row in rows}
    assert len(rows) == len(expected) == 47
    assert 1833 in expected

    m = re.search(r"\bAND p\.id NOT IN \(([^()]*)\)", _sql())
    assert m is not None
    actual = {int(x.strip()) for x in m.group(1).split(",")}
    assert actual == expected


def test_sellability_has_no_price_positive_or_image_requirement() -> None:
    sql = _sql()
    assert "p.deleted_at IS NULL" in sql
    assert "p.is_active IS TRUE AND p.is_available IS TRUE" in sql
    assert "p.base_price IS NOT NULL" in sql
    assert "base_price > 0" not in sql
    assert "product_images" not in sql
    assert "LIMIT 50;" in sql
