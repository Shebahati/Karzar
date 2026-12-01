"""Offline safety tests for PR598 current 1,365/542 PG16 sandbox-only path."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "catalog_target"))
import legacy9_migration as migration
import legacy9_step9_pg_isolated_current as current


class CurrentPg16SafetyTests(unittest.TestCase):
    def setUp(self):
        self.sample = SimpleNamespace(plan=[{}] * 1365)

    def test_rebased_production_refuses_unverified_source_even_with_flag(self):
        rows = [{"product_id": str(i),
                 "decision": "MOVE_EXISTING_REVIEW" if i <= 542 else "HOLD"}
                for i in range(1, 1366)]
        sample = SimpleNamespace(
            plan=rows, plan_sha256="invalid", products_sha256="invalid",
            categories_sha256="invalid", proposals_sha256="invalid",
        )
        moves = rows[:542]
        release = {"authorize_production_apply": True,
                   "approval_reference": "KARZAR-LEGACY9-UNAUTHORIZED-TEST"}
        with self.assertRaisesRegex(migration.GateError, "current_rebase_source_SHA_mismatch"):
            migration.render_sql(sample, moves, [{}] * 17, release, commit=True)

    def test_rebased_production_refuses_missing_release_provenance(self):
        rows = [{"product_id": str(i),
                 "decision": "MOVE_EXISTING_REVIEW" if i <= 542 else "HOLD"}
                for i in range(1, 1366)]
        sample = SimpleNamespace(
            plan=rows,
            plan_sha256="e068dcc6bcb372e43a442c32c51a8d6aff51a7193ec03d7e114745b0b703211c",
            products_sha256="ec26309e443a1bbc8d2aa35f457c75d1330295aed107740400f041567fb8c553",
            categories_sha256="3a365483e73583e4f4c331f6f038ec06bc4022583d011f2089de14bb20da4ffe",
            proposals_sha256="6cbf4eb0507fc9dab9545e264d33d5eda5b4ddb517fea609c9ed912bee298af5",
        )
        release = {"authorize_production_apply": True,
                   "approval_reference": "KARZAR-LEGACY9-UNAUTHORIZED-TEST"}
        with self.assertRaisesRegex(migration.GateError, "current_rebase_release_provenance_missing"):
            migration.render_sql(sample, rows[:542], [{}] * 17, release, commit=True)

    def test_rebased_1365_sandbox_rejects_wrong_542_count(self):
        release = {"authorize_production_apply": False,
                   "approval_reference": "KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION"}
        with self.assertRaisesRegex(migration.GateError, "current_rebase_exact_move_or_category_count_mismatch"):
            migration.render_sql(
                self.sample, [], [], release, commit=True,
                sandbox_test_database="karzar_legacy9_sandbox",
            )

    def test_rebased_manifest_file_hash_and_exact_counts(self):
        with tempfile.TemporaryDirectory(prefix="pr598-manifest-test-") as folder:
            root = Path(folder)
            previous, regenerated = root / "previous", root / "regenerated"
            previous.mkdir()
            regenerated.mkdir()
            files = {}
            for name in current.FILES:
                value = ("sample:" + name).encode("utf8")
                (previous / name).write_bytes(value)
                (regenerated / name).write_bytes(value)
                files[name] = hashlib.sha256(value).hexdigest()
            expected = {
                "status": "REBASE_REVIEW_ONLY_NOT_RELEASE_READY",
                "production_apply_authorized": False, "db_access": "NONE",
                "git_mutations": "NONE", "sql_emitted": False,
                "historical_rows": 1385, "current_rows": 1365,
                "approved_current_moves": 542, "protected_current": 823,
                "existing_moves": 58, "new_moves": 484,
                "new_category_proposals": 17, "file_sha256": files,
            }
            (previous / "05_REBASE_MANIFEST.json").write_text(
                json.dumps(expected, ensure_ascii=False), encoding="utf-8"
            )
            current.verify_rebased(previous, regenerated, expected)
            (previous / current.FILES[0]).write_text("tampered", encoding="utf8")
            with self.assertRaisesRegex(migration.GateError, "rebase_csv_mismatch"):
                current.verify_rebased(previous, regenerated, expected)

    def test_wrong_manifest_or_approval_state_rejected(self):
        with tempfile.TemporaryDirectory(prefix="pr598-manifest-test-") as folder:
            p = Path(folder)
            (p / "05_REBASE_MANIFEST.json").write_text(
                '{"status":"PASS","production_apply_authorized":true}',
                encoding="utf8",
            )
            with self.assertRaisesRegex(migration.GateError, "manifest_mismatch"):
                current.verify_rebased(p, p, {"status":"REBASE_REVIEW_ONLY_NOT_RELEASE_READY"})

    def test_no_automatic_production_access_or_sql_files_in_entrypoint(self):
        source = Path(current.__file__).read_text(encoding="utf-8")
        self.assertIn("isolated.run(", source)
        self.assertIn("audit_override=cohort", source)
        self.assertIn("verify_rebased(rebased, output, receipt)", source)
        self.assertNotIn("ssh_run(", source)
        self.assertNotIn("subprocess.run(['ssh'", source)


if __name__ == "__main__":
    unittest.main()
