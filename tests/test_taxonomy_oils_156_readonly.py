"""Offline regression tests: oil pilot never connects to Production."""
from __future__ import annotations

import csv
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from audit_taxonomy_oils_156_readonly import (  # noqa: E402
    FROZEN_COUNT,
    _write_outputs,
    protected_ids_from_dossier,
    reconcile,
)


def fixture_dossier(ids: list[int], protected: str = "YES_PROTECTED_27") -> str:
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=[
        "category_id", "protected_cohort", "published_code", "product_ids",
    ])
    writer.writeheader()
    writer.writerow({
        "category_id": "156", "protected_cohort": protected,
        "published_code": "KZ.CAT.FLUIDS_INDUSTRIAL_OIL",
        "product_ids": "|".join(str(x) for x in ids),
    })
    return stream.getvalue()


def product(pid: int, cid: int, *, active: str = "t", available: str = "t",
            price: str = "100000") -> dict[str, str]:
    return {
        "product_id": str(pid), "category_id": str(cid), "sku": f"OIL-{pid}",
        "product_name": f"Test item {pid}", "brand": "Sample", "is_active": active,
        "is_available": available, "base_price": price,
    }


class ProtectedOilPilotTests(unittest.TestCase):
    def setUp(self):
        self.ids = tuple(range(1000, 1000 + FROZEN_COUNT))
        self.categories = [{"id": "156"}, {"id": "164"}, {"id": "116"}]

    def test_exact_27_distinct_ids_and_order(self):
        ids = protected_ids_from_dossier(fixture_dossier(list(self.ids)))
        self.assertEqual(ids, self.ids)

    def test_dossier_wrong_size_rejected(self):
        with self.assertRaises(ValueError):
            protected_ids_from_dossier(fixture_dossier(list(self.ids[:-1])))

    def test_dossier_duplicate_ids_rejected(self):
        broken = list(self.ids)
        broken[-1] = broken[0]
        with self.assertRaises(ValueError):
            protected_ids_from_dossier(fixture_dossier(broken))

    def test_dossier_unprotected_rejected(self):
        with self.assertRaises(ValueError):
            protected_ids_from_dossier(fixture_dossier(list(self.ids), protected="NO"))

    def test_dossier_bad_stable_code_rejected(self):
        text = fixture_dossier(list(self.ids)).replace("KZ.CAT.FLUIDS_INDUSTRIAL_OIL", "CHANGED")
        with self.assertRaises(ValueError):
            protected_ids_from_dossier(text)

    def test_unchanged_pilot_still_needs_human_review(self):
        rows, additions, summary = reconcile(
            self.ids, [product(x, 156) for x in self.ids], self.categories
        )
        self.assertEqual(len(rows), 27)
        self.assertEqual(len(additions), 0)
        self.assertEqual(summary["protected_remain_in_156"], 27)
        self.assertEqual(summary["protected_missing_from_non_deleted_census"], 0)
        self.assertEqual(summary["selected_category_recount"]["156"]["current_direct_non_deleted"], 27)
        self.assertTrue(all(r["target_approved"] == "NO" for r in rows))
        self.assertTrue(all(r["review_status"] == "PRODUCT_LEVEL_EVIDENCE_REQUIRED" for r in rows))

    def test_deleted_or_missing_product_reported_not_guessed(self):
        rows, _, s = reconcile(
            self.ids, [product(x, 156) for x in self.ids[1:]], self.categories
        )
        self.assertEqual(s["protected_missing_from_non_deleted_census"], 1)
        self.assertEqual(rows[0]["census_status"], "NOT_IN_NONDELETED_CENSUS")
        self.assertEqual(rows[0]["sku"], "")

    def test_moved_product_is_held_for_review(self):
        products = [product(x, 156 if x != self.ids[0] else 164) for x in self.ids]
        rows, _, s = reconcile(self.ids, products, self.categories)
        self.assertEqual(rows[0]["census_status"], "MOVED_FROM_156_REVIEW")
        self.assertEqual(s["protected_moved_from_156"], 1)
        self.assertEqual(s["protected_remain_in_156"], 26)

    def test_new_products_in_156_not_added_to_protected_cohort(self):
        products = [product(x, 156) for x in self.ids] + [product(99999, 156)]
        rows, additions, s = reconcile(self.ids, products, self.categories)
        self.assertEqual(len(rows), 27)
        self.assertEqual(len(additions), 1)
        self.assertEqual(additions[0]["census_status"], "NEW_IN_CATEGORY_156_SINCE_FROZEN_CENSUS")
        self.assertEqual(s["additional_non_deleted_products_in_156"], 1)

    def test_duplicate_live_id_fail_closed(self):
        products = [product(x, 156) for x in self.ids] + [product(self.ids[0], 156)]
        with self.assertRaises(ValueError):
            reconcile(self.ids, products, self.categories)

    def test_duplicate_category_id_fail_closed(self):
        with self.assertRaises(ValueError):
            reconcile(self.ids, [], [{"id": "156"}, {"id": "156"}])

    def test_sellable_requires_active_available_and_nonnull_price(self):
        products = [product(x, 156) for x in self.ids]
        products[0]["is_active"] = "f"
        products[1]["is_available"] = "f"
        products[2]["base_price"] = ""
        rows, _, _ = reconcile(self.ids, products, self.categories)
        self.assertEqual([r["sellable"] for r in rows[:4]], [
            "False", "False", "False", "True",
        ])

    def test_output_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "report"
            _write_outputs(out, {"a.txt": "hello"})
            self.assertTrue((out / "SHA256SUMS.txt").exists())
            with self.assertRaises(RuntimeError):
                _write_outputs(out, {"a.txt": "replacement"})


if __name__ == "__main__":
    unittest.main()
