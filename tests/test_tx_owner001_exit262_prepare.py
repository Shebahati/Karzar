"""Regression gates for TX-OWNER-001 soft-delete SQL preparation only."""
from __future__ import annotations

import csv
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/catalog_target"))
import tx_owner001_exit262_prepare as mod


class Exit262Tests(unittest.TestCase):
    def sample(self):
        rows = []
        for i in range(1, 1366):
            cat = "158" if i <= 196 else "160" if i <= 262 else "47"
            rows.append({
                "product_id": str(i), "sku": f"SKU-{i}",
                "source_category_id": cat,
                "decision": "HOLD_POLICY" if i <= 262 else "HOLD",
                "name_sha256": "a" * 64,
            })
        return rows

    def test_expected_cohort_boundaries_and_exact_ids(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "plan.csv"
            rows = self.sample()
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=rows[0].keys())
                w.writeheader()
                w.writerows(rows)
            with patch.object(mod, "sha", return_value=mod.SOURCE_SHA256):
                cohort = mod.cohort(p)
            self.assertEqual(len(cohort), 262)
            self.assertEqual(sum(r["source_category_id"] == "158" for r in cohort), 196)
            self.assertEqual(sum(r["source_category_id"] == "160" for r in cohort), 66)
            self.assertEqual(len({r["product_id"] for r in cohort}), 262)

    def test_source_sha_must_match_before_sql(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "plan.csv"
            p.write_text("not the frozen plan", encoding="utf-8")
            with self.assertRaisesRegex(mod.GateError, "PLAN_SHA_MISMATCH"):
                mod.cohort(p)

    def test_strict_sql_and_trigger_protection(self):
        rows = self.sample()[:262]
        sql = mod.prepare_apply(rows)
        self.assertIn("BEGIN ISOLATION LEVEL SERIALIZABLE;", sql)
        self.assertIn("live category count drift", sql)
        self.assertIn("live identity mismatch", sql)
        self.assertIn("availability drift", sql)
        self.assertIn("IF n<>262", sql)
        self.assertIn("IF avail<>167", sql)
        self.assertIn("AND p.category_id=e.category_id", sql)
        self.assertIn("to_jsonb(p)-'deleted_at'-'is_active'-'is_available'-'updated_at'", sql)
        self.assertIn("INSERT INTO product_change_logs", sql)
        self.assertIn("jsonb_build_object", sql)
        self.assertEqual(sql.count("UPDATE products p"), 1)
        self.assertEqual(sql.count("END;\n$txexit$;"), 2)
        self.assertNotIn("END $txexit$;", sql)
        self.assertNotIn("DELETE FROM products", sql)
        self.assertNotIn("DROP TABLE products", sql)
        self.assertTrue(sql.rstrip().endswith("COMMIT;"))

    def test_postcheck_is_read_only(self):
        sql = mod.prepare_postcheck(self.sample()[:262])
        self.assertIn("REPEATABLE READ READ ONLY", sql)
        self.assertIn("WITH kz_exit_expected(id,sku,category_id,name_sha)", sql)
        self.assertIn("audit_previously_available", sql)
        self.assertNotIn("CREATE TEMP TABLE", sql)
        self.assertNotIn("UPDATE products", sql)
        self.assertTrue(sql.rstrip().endswith("ROLLBACK;"))


if __name__ == "__main__":
    unittest.main()
