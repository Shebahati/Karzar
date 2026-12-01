"""PR598 Nov19 release preparation must remain an owner-review artifact."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "catalog_target"))

import legacy9_migration as legacy
import legacy9_pg_isolated as isolated
import legacy9_rollback as rollback
import legacy9_step9_prepare_release_review as prepare
import legacy9_step9_release_sql as release_files


class ReleaseReviewTests(unittest.TestCase):
    def make_audit(self):
        plan = [
            {"product_id": str(i),
             "decision": ("MOVE_EXISTING_REVIEW" if i <= 58
                          else "MOVE_NEW_REVIEW" if i <= 542
                          else "HOLD")}
            for i in range(1, 1366)
        ]
        proposals = [
            {"code": f"CAT_{i:02d}", "name_fa": f"Test {i}",
             "parent_existing_id": "1", "slug": f"test-leaf-{i}"}
            for i in range(1, 18)
        ]
        return SimpleNamespace(
            plan=plan, proposals=proposals,
            plan_sha256="sample-plan", products_sha256="sample-products",
            categories_sha256="sample-categories",
            proposals_sha256="sample-proposals",
        )

    def test_template_contains_exact_count_but_no_release_authorization(self):
        candidate = prepare.candidate(self.make_audit())
        self.assertEqual(candidate["approved_move_count"], 542)
        self.assertEqual(len(candidate["approved_product_ids"]), 542)
        self.assertEqual(len(candidate["approved_new_categories"]), 17)
        self.assertEqual(candidate["approval_status"], "PENDING_OWNER_RELEASE")
        self.assertFalse(candidate["authorize_production_apply"])
        self.assertFalse(candidate["approve_policy_overrides"])
        self.assertEqual(candidate["release_scope"], "PR598_CURRENT_542_ONLY")

    def test_frozen_source_digest_and_snapshot_pinning(self):
        self.assertEqual(
            prepare.EXPECTED_REBASE_SHA["02_REBASED_PLAN_1365.csv"],
            "e068dcc6bcb372e43a442c32c51a8d6aff51a7193ec03d7e114745b0b703211c",
        )
        self.assertEqual(prepare.SOURCE_HEAD,
                         "5a82529b1909b53b8f794238edf45e50e7d12eb7")
        self.assertEqual(prepare.SNAPSHOT_TIME,
                         "2026-11-19 08:42:51.472242+00")

    def test_trigger_aware_protection_excludes_only_category_and_updated_at(self):
        forward = Path(legacy.__file__).read_text(encoding="utf-8")
        reverse = Path(rollback.__file__).read_text(encoding="utf-8")
        sandbox = Path(isolated.__file__).read_text(encoding="utf-8")
        self.assertEqual(
            forward.count("to_jsonb(p) - 'category_id' - 'updated_at'"), 2
        )
        self.assertEqual(
            reverse.count("to_jsonb(p)-'category_id'-'updated_at'"), 2
        )
        self.assertIn("CREATE TRIGGER trg_products_updated_at", sandbox)
        self.assertIn("UPDATED_AT_ONLY_ALLOWED_OTHER_COLUMNS_BLOCKED", sandbox)
        self.assertIn("unrelated_column_trigger_did_not_fail_closed", sandbox)
        self.assertEqual(sandbox.count("RETURNS trigger AS $pr598$"), 3)
        self.assertEqual(sandbox.count("END;\n$pr598$ LANGUAGE plpgsql;"), 1)
        self.assertEqual(sandbox.count("END; $pr598$ LANGUAGE plpgsql"), 2)
        self.assertNotIn("RETURNS trigger AS $\n", sandbox)

    def test_release_sql_prep_refuses_missing_independent_approval(self):
        with tempfile.TemporaryDirectory(prefix="pr598-missing-approval-") as folder:
            p = Path(folder)
            with self.assertRaisesRegex(legacy.GateError, "owner_release_missing"):
                release_files.run("prepare-apply", p, p, p / "NO_APPROVAL.json", p / "out")
            self.assertFalse((p / "out").exists())

    def test_release_sql_prep_refuses_unsupported_mode(self):
        with tempfile.TemporaryDirectory(prefix="pr598-bad-mode-") as folder:
            p = Path(folder)
            with self.assertRaisesRegex(legacy.GateError, "bad_mode"):
                release_files.run("execute", p, p, p / "NO_APPROVAL.json", p / "out")

    def test_release_runner_cannot_execute_database_or_sql(self):
        source = Path(prepare.__file__).read_text(encoding="utf-8")
        self.assertIn('sql_emitted": False', source)
        self.assertIn('db_access": "NONE"', source)
        self.assertIn('approval_status": "PENDING_OWNER_RELEASE"', source)
        self.assertIn("legacy.render_sql(", source)
        self.assertIn("commit=False", source)
        self.assertNotIn("psql", source)
        self.assertNotIn("docker", source)


if __name__ == "__main__":
    unittest.main()
