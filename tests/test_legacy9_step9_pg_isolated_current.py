"""Offline safety tests for PR598 current 1,365/542 PG16 sandbox-only path."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "catalog_target"))
import legacy9_migration as migration
import legacy9_step9_pg_isolated_current as current


class CurrentPg16SafetyTests(unittest.TestCase):
    def setUp(self):
        self.sample = SimpleNamespace(plan=[{}] * 1365)

    def test_rebased_1365_cannot_render_production_sql_even_with_flag(self):
        release = {"authorize_production_apply": True,
                   "approval_reference": "KARZAR-LEGACY9-UNAUTHORIZED-TEST"}
        with self.assertRaisesRegex(
            migration.GateError, "current_rebase_production_renderer_not_authorized"
        ):
            migration.render_sql(self.sample, [], [], release, commit=True)

    def test_rebased_1365_sandbox_rejects_wrong_542_count(self):
        release = {"authorize_production_apply": False,
                   "approval_reference": "KARZAR-LEGACY9-ISOLATED-TEST-NOT-PRODUCTION"}
        with self.assertRaisesRegex(migration.GateError, "current_rebase_sandbox_exact_count_mismatch"):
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
