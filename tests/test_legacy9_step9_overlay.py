"""PR598 Step 9: exact 550 approved review overlay and fail-closed negative gates.

All tests use synthetic snapshot files. No DB, Docker, network, Git or writes
outside a temporary test folder. Old 1,385 frozen plan remains untouched.
"""
from __future__ import annotations

import csv
import importlib
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/catalog_target"))
migration = importlib.import_module("legacy9_migration")
review_overlay = importlib.import_module("legacy9_step9_overlay").review_overlay

DATA = ROOT / "audit/taxonomy-legacy9-20261114"
LEDGER = DATA / "rebases/20261118/owner_approved_550_review_only.json"
FIXTURE_CATEGORIES = ROOT / "tests/fixtures/legacy9_categories_135.csv"


def dump_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class Step9OwnerOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix="pr598-review-tests-")
        cls.products = Path(cls.tmp.name) / "products.csv"
        frozen = migration.csvrows(DATA / "locked_sku_decisions_1385.csv")
        evidence = migration.rows_by(migration.csvrows(DATA / "sku_evidence_1385.csv"),
                                   "product_id")
        dump_csv(cls.products, [
            {
                "product_id": p["product_id"], "sku": p["sku"],
                "legacy_category_id": p["source_category_id"],
                "current_category_id": p["source_category_id"],
                "product_name": evidence[p["product_id"]]["product_name"],
                "is_active": "t", "is_deleted": "f",
            }
            for p in frozen
        ])
        cls.historical = migration.audit(
            cls.products, FIXTURE_CATEGORIES,
            DATA / "locked_sku_decisions_1385.csv",
            DATA / "sku_evidence_1385.csv",
            DATA / "category_proposals_v2.csv",
        )
        cls.review = review_overlay(cls.historical, LEDGER)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_550_835_partition_and_staged_categories(self):
        a = self.review
        counts = Counter(r["decision"] for r in a.plan)
        self.assertEqual(counts, {
            "MOVE_EXISTING_REVIEW": 58, "MOVE_NEW_REVIEW": 492,
            "KEEP": 377, "KEEP_REVIEW": 2, "HOLD": 194,
            "HOLD_POLICY": 262,
        })
        self.assertEqual(len(a.plan), 1385)
        self.assertEqual(len(a.proposals), 17)
        self.assertEqual(sum(int(x["required_migration_count"]) for x in a.proposals), 492)
        self.assertTrue(all(x["create_authorized"] == "NO" for x in a.proposals))
        self.assertNotIn("OEM_LATHE_CHUCK_SPARES", {p["code"] for p in a.proposals})
        self.assertNotEqual(a.plan_sha256, self.historical.plan_sha256)

    def test_274_old_holds_now_only_exactly_approved(self):
        old = {x["product_id"]: x for x in self.historical.plan}
        new = {x["product_id"]: x for x in self.review.plan}
        changed_holds = [pid for pid, row in old.items()
                         if row["decision"] == "HOLD"
                         and new[pid]["decision"] in migration.MOVE_STATUSES]
        self.assertEqual(len(changed_holds), 274)
        self.assertEqual(new["7009"]["new_category_code"], "MAG_DRILL_PILOT_PINS")
        self.assertEqual(new["7020"]["new_category_code"], "MAG_DRILL_PILOT_PINS")
        self.assertEqual(old["7009"]["new_category_code"], "CUT_ANNULAR")
        untouched = [pid for pid in old if new[pid]["decision"] not in migration.MOVE_STATUSES]
        self.assertEqual(len(untouched), 835)

    def fake_release(self):
        a = self.review
        moves = [r for r in a.plan if r["decision"] in migration.MOVE_STATUSES]
        return {
            "issue": 354, "pr": 598, "database": "karzar_staging",
            "plan_sha256": a.plan_sha256,
            "products_sha256": a.products_sha256,
            "categories_sha256": a.categories_sha256,
            "approval_status": "OWNER_APPROVED",
            "approval_reference": "KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION",
            "approved_move_count": len(moves),
            "approved_product_ids": [int(r["product_id"]) for r in moves],
            "approved_new_categories": [
                {"code": p["code"], "name_fa": p["name_fa"],
                 "parent_id": int(p["parent_existing_id"]), "slug": p["slug"]}
                for p in a.proposals
            ],
            "approve_policy_overrides": False,
            "authorize_production_apply": False,
        }

    def check_release(self, release, commit=False):
        with tempfile.TemporaryDirectory(prefix="step9-owner-release-") as tmp:
            file = Path(tmp) / "SYNTHETIC_NOT_OWNER_APPROVAL.json"
            file.write_text(json.dumps(release, ensure_ascii=False), encoding="utf-8")
            return migration.load_owner_release(self.review, file, require_commit=commit)

    def test_guarded_550_sql_can_be_prepared_only_for_isolated_rollback(self):
        moves, cats, owner = self.check_release(self.fake_release())
        self.assertEqual((len(moves), len(cats)), (550, 17))
        sql = migration.render_sql(self.review, moves, cats, owner,
                                   commit=False, sandbox_test_database="karzar_legacy9_sandbox")
        self.assertIn("moved=% categories=17", sql)
        self.assertIn("LEGACY9 update mismatch % expected 550", sql)
        self.assertIn("LEGACY9 product identity mismatch", sql)
        self.assertIn("LEGACY9 category slug collision", sql)
        self.assertIn("ROLLBACK;\n", sql[-20:])
        self.assertFalse(sql.endswith("COMMIT;\n"))
        self.assertIn("karzar_legacy9_sandbox", sql)

    def test_production_commit_still_refused(self):
        moves, cats, owner = self.check_release(self.fake_release())
        with self.assertRaisesRegex(migration.GateError, "production_apply_not_explicitly_authorized"):
            self.check_release(self.fake_release(), commit=True)
        with self.assertRaisesRegex(migration.GateError,
                                    "production_apply_not_explicitly_authorized_at_sql_renderer"):
            migration.render_sql(self.review, moves, cats, owner, commit=True)

    def test_canonical_slug_forgery_refused(self):
        release = self.fake_release()
        release["approved_new_categories"][0]["slug"] = "forged-annular-slug"
        with self.assertRaisesRegex(migration.GateError, "owner_canonical_slug_mismatch"):
            self.check_release(release)

    def test_unapproved_row_refused_even_with_synthetic_release(self):
        release = self.fake_release()
        protected = next(r["product_id"] for r in self.review.plan
                         if r["decision"] == "HOLD")
        release["approved_product_ids"].append(int(protected))
        release["approved_move_count"] += 1
        with self.assertRaisesRegex(migration.GateError, "non_candidate_in_owner_allowlist"):
            self.check_release(release)

    def test_ledger_tampering_is_rejected(self):
        data = json.loads(LEDGER.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "tampered.json"
            data["approved_ranges"]["TOOL_TAP_HOLDER"] = "6280-6322,6378-6386,7100"
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(migration.GateError):
                review_overlay(self.historical, dest)

    def test_category_metadata_tampering_is_rejected(self):
        data = json.loads(LEDGER.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "bad-slug.json"
            data["new_categories"][0][3] = "annular-chucks"
            dest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            with self.assertRaisesRegex(migration.GateError, "category_design_sha256_mismatch"):
                review_overlay(self.historical, dest)

    def test_legacy_fixture_and_review_are_independent(self):
        self.assertEqual(
            sum(r["decision"] in migration.MOVE_STATUSES for r in self.historical.plan), 377
        )
        self.assertEqual(
            sum(r["decision"] in migration.MOVE_STATUSES for r in self.review.plan), 550
        )
        self.assertEqual(self.historical.proposals[0]["required_migration_count"], "187")
        self.assertEqual(
            next(r for r in self.review.proposals if r["code"] == "CUT_ANNULAR")
            ["required_migration_count"], "135"
        )


if __name__ == "__main__":
    unittest.main()
