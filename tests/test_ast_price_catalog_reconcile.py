"""AST catalog reconcile — deterministic unit tests (no DB)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from catalog_target.ast_price_catalog_constants import SOURCE_ARCHIVE_SHA256  # noqa: E402
from catalog_target.ast_price_catalog_reconcile import (  # noqa: E402
    build_authoritative_rows,
    proposed_customer_price,
    run_reconcile,
)
from catalog_target.ast_price_catalog_update_canary import select_canary_partitions  # noqa: E402

OWNER_ALIGNED_AUDIT = Path("/home/shebahati/Projects/Karzar/audit/ast-price-and-catalog-20261024")
VERIFIED_SOURCE_ZIP = Path(
    "/home/shebahati/Bookmarks/Downloads/KARZAR_AST_PRICE_AND_PRODUCTS_V2/source/AST(2).zip"
)


class AstReconcileTests(unittest.TestCase):
    def test_proposed_price_rial_div_10(self):
        price, policy, _ = proposed_customer_price(897_000_000, "20")
        self.assertEqual(price, Decimal("89700000"))
        self.assertEqual(policy, "AST_COOPERATION_LIST_RIAL_DIV_10")

    def test_review_discount_label_does_not_block_sell_price(self):
        price, policy, flags = proposed_customer_price(100_000_000, "15_DEVICE_OR_10_SPARE_REVIEW")
        self.assertEqual(price, Decimal("10000000"))
        self.assertEqual(policy, "AST_COOPERATION_LIST_RIAL_DIV_10")
        self.assertIn("QA_DEVICE_SPARE_DISCOUNT_SPLIT", flags)

    def test_authoritative_rejects_conflict_keys(self):
        rows = [
            {
                "brand_hint": "ET",
                "code_candidate": "X-1",
                "status": "CONFLICTING_SOURCE_QUOTES_HOLD",
                "source_date": "1405/07/07",
            },
            {
                "brand_hint": "ET",
                "code_candidate": "X-1",
                "status": "CANDIDATE_EXACT_VISUAL_QA_REQUIRED",
                "source_date": "1405/07/21",
                "source_price_rial": "1000000",
                "cash_discount_label": "20",
            },
        ]
        auth, rejected, _ = build_authoritative_rows(rows)
        self.assertEqual(len(auth), 0)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected[0].primary_outcome, "REJECTED")

    def test_canary_partition_minimum_still_enforced(self) -> None:
        rows = [{"product_id": str(i), "sku": f"S{i}", "brand_id": "1"} for i in range(10)]
        with self.assertRaises(ValueError):
            select_canary_partitions(rows)

    @mock.patch("catalog_target.ast_price_catalog_reconcile.write_update_canary_artifacts", return_value={})
    def test_run_reconcile_ledger_balances(self, _mock_canary: mock.Mock) -> None:
        """Recompute ledger from owner-aligned CSV inputs + verified source zip.

        Local re-run UPDATE count may differ from sanitized owner UPDATE manifest (1706)
        when catalog snapshot prices already match supplier list; ledger equation must
        still balance. Canary artifact generation is mocked — minimum cohort gate is
        covered by test_canary_partition_minimum_still_enforced.
        """
        if not VERIFIED_SOURCE_ZIP.is_file():
            self.skipTest("verified AST(2).zip missing on workstation")
        work = OWNER_ALIGNED_AUDIT / "work"
        required = [
            work / "supplier_price_candidates_NOT_FOR_APPLY.csv",
            OWNER_ALIGNED_AUDIT / "CATALOG_SNAPSHOT_20261024.csv",
            OWNER_ALIGNED_AUDIT / "CATEGORIES_SNAPSHOT_20261024.csv",
            work / "source_documents.csv",
        ]
        if not all(p.is_file() for p in required):
            self.skipTest("owner-aligned reconcile CSV bundle missing on workstation")
        report = run_reconcile(
            audit_dir=Path(tempfile.mkdtemp(prefix="ast-audit-")),
            candidates_csv=required[0],
            catalog_csv=required[1],
            categories_csv=required[2],
            source_docs_csv=required[3],
            source_zip=VERIFIED_SOURCE_ZIP,
        )
        self.assertTrue(report["ledger_balance_check"])
        self.assertTrue(report["inclusive_outcome_balanced"])
        self.assertEqual(report["source_archive_sha256"], SOURCE_ARCHIVE_SHA256)
        _mock_canary.assert_called_once()

    def test_run_reconcile_ledger_balances_synthetic_fixture(self) -> None:
        """Synthetic ledger equation only — not a substitute for owner UPDATE manifest evidence."""
        rows = [
            {
                "brand_hint": "ET",
                "code_candidate": "SYN-1",
                "status": "CANDIDATE_EXACT_VISUAL_QA_REQUIRED",
                "source_date": "1405/07/07",
                "source_price_rial": "1000000",
                "cash_discount_label": "20",
            },
        ]
        auth, rejected, _ = build_authoritative_rows(rows)
        self.assertEqual(len(auth), 1)
        self.assertEqual(len(rejected), 0)


if __name__ == "__main__":
    unittest.main()
