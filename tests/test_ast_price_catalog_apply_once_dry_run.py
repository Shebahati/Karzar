"""Regression tests for ast_price_catalog_apply_once dry-run CLI (no production DB)."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
OPS = SCRIPTS / "ops"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(OPS) not in sys.path:
    sys.path.insert(0, str(OPS))

from catalog_target.ast_price_catalog_constants import (  # noqa: E402
    PRICING_POLICY_ID,
    SOURCE_ARCHIVE_SHA256,
)


def _minimal_update_csv(path: Path, *, product_id: int = 900001, sku: str = "AST-DRYRUN-1") -> None:
    path.write_text(
        "product_id,sku,brand,current_price,proposed_price,absolute_diff,percent_diff,"
        "pricing_policy_id,expected_current_price,validation_result\n"
        f"{product_id},{sku},ET,100,110,10,10,{PRICING_POLICY_ID},100,OK\n",
        encoding="utf-8",
    )


class ApplyOnceDryRunTests(unittest.TestCase):
    def test_dry_run_valid_manifest_no_db_connect(self) -> None:
        import ast_price_catalog_apply_once as cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            audit = Path(tmp)
            _minimal_update_csv(audit / "UPDATE_PRODUCTS.csv")
            (audit / "CREATE_PRODUCTS.csv").write_text("", encoding="utf-8")
            (audit / "sanitized").mkdir(parents=True, exist_ok=True)
            buf = io.StringIO()
            with mock.patch.object(cli, "connect_runtime_db") as mock_db:
                mock_db.side_effect = RuntimeError("must not connect on dry run")
                with mock.patch("sys.argv", ["prog", "--audit-dir", str(audit)]):
                    with redirect_stdout(buf):
                        rc = cli.main()
            self.assertEqual(rc, 0)
            mock_db.assert_not_called()
            out = json.loads(buf.getvalue())
            self.assertEqual(out["status"], "dry_run")
            self.assertEqual(out["updates"], 1)
            self.assertTrue(out["stage_product_id_allowlist_sha256"])

    def test_apply_blocked_on_manifest_sha_mismatch_without_db(self) -> None:
        import ast_price_catalog_apply_once as cli  # noqa: E402

        with tempfile.TemporaryDirectory() as tmp:
            audit = Path(tmp)
            _minimal_update_csv(audit / "UPDATE_PRODUCTS.csv")
            (audit / "CREATE_PRODUCTS.csv").write_text("", encoding="utf-8")
            (audit / "sanitized").mkdir(parents=True, exist_ok=True)
            with mock.patch.object(cli, "connect_runtime_db") as mock_db:
                with mock.patch(
                    "sys.argv",
                    [
                        "prog",
                        "--audit-dir",
                        str(audit),
                        "--apply",
                        "--confirm-production-write",
                        "--owner-authorization",
                        "AUTHORIZE_AST_PRICE_CATALOG_APPLY",
                        "--confirm-source-sha256",
                        SOURCE_ARCHIVE_SHA256,
                        "--confirm-update-manifest-sha256",
                        "deadbeef",
                        "--confirm-create-manifest-sha256",
                        "MANIFEST_ABSENT",
                        "--confirm-update-count",
                        "1",
                        "--confirm-create-count",
                        "0",
                        "--database-url",
                        "postgresql://noop",
                    ],
                ):
                    rc = cli.main()
            mock_db.assert_not_called()
            self.assertEqual(rc, 2)


if __name__ == "__main__":
    unittest.main()
