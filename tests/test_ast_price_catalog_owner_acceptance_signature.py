"""OpenSSH sshsig detached signature tests for owner acceptance records."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from catalog_target.ast_price_catalog_manifest_acceptance import (  # noqa: E402
    OWNER_MANIFEST_ACCEPTED,
    acceptance_record_digest,
    assert_owner_manifest_acceptance_gate,
    build_update_stage_owner_bundle,
)
from catalog_target.ast_price_catalog_owner_acceptance_signature import (  # noqa: E402
    OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE,
    assert_owner_acceptance_detached_signature,
)
from catalog_target.ast_price_catalog_owner_acceptance_trust import (  # noqa: E402
    build_trust_anchor_payload,
    canonical_allowed_signers_path,
)
from catalog_target.ast_price_catalog_stage1_bindings import (  # noqa: E402
    STAGE1_OWNER_BUNDLE_SHA256,
)
from catalog_target.sales_wave_apply import ApplyAbort  # noqa: E402


class OwnerAcceptanceSignatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.audit_dir = self.tmp / "audit" / "ast-price-and-catalog-20261024"
        self.sanitized = self.audit_dir / "sanitized"
        self.sanitized.mkdir(parents=True)
        self.key = self.tmp / "owner_ed25519"
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-f", str(self.key), "-N", "", "-C", "karzar-owner@test"],
            check=True,
            capture_output=True,
        )
        b64 = self.key.with_suffix(self.key.suffix + ".pub").read_text().split()[1]
        self.principal = "karzar-owner@test"
        canonical_allowed_signers_path(self.audit_dir).write_text(
            f'{self.principal} namespaces="{OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE}" '
            f"ssh-ed25519 {b64}\n",
            encoding="utf-8",
        )
        anchor = build_trust_anchor_payload(audit_dir=self.audit_dir, repo_root=ROOT)
        (self.sanitized / "OWNER_ACCEPTANCE_TRUST_ANCHOR.json").write_text(
            json.dumps(anchor, indent=2) + "\n",
            encoding="utf-8",
        )

    def _sign_record(self, record_path: Path) -> Path:
        subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "sign",
                "-f",
                str(self.key),
                "-n",
                OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE,
                str(record_path),
            ],
            check=True,
            capture_output=True,
            input=b"y\n",
        )
        sig_path = Path(str(record_path) + ".sig")
        self.assertTrue(sig_path.is_file())
        return sig_path

    def _stage_record(self, *, commit_sha: str, bundle_sha: str) -> Path:
        record = {
            "record_schema_version": "1",
            "apply_cohort": "update",
            "update_stage": "stage1",
            "owner_acceptance_status": OWNER_MANIFEST_ACCEPTED,
            "owner_acceptance_id": "owner-accept-001",
            "owner_acceptance_at": "2026-10-25T12:00:00Z",
            "owner_acceptance_by": self.principal,
            "repository_commit_sha": commit_sha,
            "manifest_bundle_sha256": bundle_sha,
            "stage_manifest_sha256": "ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            "master_update_manifest_sha256": "7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
            "product_id_allowlist_sha256": "35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
            "pricing_policy_id": "AST_COOPERATION_LIST_RIAL_DIV_10",
            "expected_update_count": 5,
            "product_ids": [1067, 1078, 1168, 1176, 1680],
        }
        body = {k: v for k, v in record.items() if k != "acceptance_record_digest"}
        record["acceptance_record_digest"] = acceptance_record_digest(body)
        path = self.tmp / "OWNER_ACCEPTANCE_RECORD_UPDATE_STAGE1.json"
        path.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return path

    def _stage_bundle_path(self) -> Path:
        bundle = build_update_stage_owner_bundle(
            update_stage="stage1",
            master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
            stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            ledger_manifest_sha256="353ffebe948ed8c6e60db1cc9447805a2967af0b3b3cfb8b829a491be80d7003",
            expected_update_count=5,
            product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
        )
        path = self.sanitized / "OWNER_MANIFEST_BUNDLE_UPDATE_STAGE1.json"
        path.write_text(json.dumps(bundle), encoding="utf-8")
        return path

    def test_valid_signature_verifies(self) -> None:
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        sig_path = self._sign_record(record_path)
        assert_owner_acceptance_detached_signature(
            record_path=record_path,
            signature_path=sig_path,
            allowed_signers_path=canonical_allowed_signers_path(self.audit_dir),
            expected_principal=self.principal,
        )

    def test_modified_record_rejected(self) -> None:
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        sig_path = self._sign_record(record_path)
        record_path.write_text(record_path.read_text() + " ", encoding="utf-8")
        with self.assertRaises(ApplyAbort):
            assert_owner_acceptance_detached_signature(
                record_path=record_path,
                signature_path=sig_path,
                allowed_signers_path=canonical_allowed_signers_path(self.audit_dir),
                expected_principal=self.principal,
            )

    def test_operator_allowed_signers_substitution_rejected(self) -> None:
        evil = self.tmp / "evil_allowed"
        evil.write_text(canonical_allowed_signers_path(self.audit_dir).read_text(), encoding="utf-8")
        bundle_path = self._stage_bundle_path()
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        record_path = self._stage_record(commit_sha=head, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort) as ctx:
            assert_owner_manifest_acceptance_gate(
                cohort="update",
                bundle_path=bundle_path,
                confirm_manifest_bundle_sha256=STAGE1_OWNER_BUNDLE_SHA256,
                confirm_owner_acceptance_id="owner-accept-001",
                live_update_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                live_create_manifest_sha256="MANIFEST_ABSENT",
                live_update_count=5,
                live_create_count=0,
                owner_acceptance_record_path=record_path,
                confirm_update_stage="stage1",
                confirm_stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                confirm_master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
                confirm_product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
                repo_root=ROOT,
                audit_dir=self.audit_dir,
                owner_acceptance_signature_path=sig_path,
                operator_supplied_allowed_signers_path=evil,
            )
        self.assertIn("substitution", str(ctx.exception))

    def test_gate_rejects_wrong_product_ids(self) -> None:
        bundle_path = self._stage_bundle_path()
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        record_path = self._stage_record(commit_sha=head, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        record = json.loads(record_path.read_text())
        record["product_ids"] = [1067, 1078, 1168, 1176, 9999]
        body = {k: v for k, v in record.items() if k != "acceptance_record_digest"}
        record["acceptance_record_digest"] = acceptance_record_digest(body)
        record_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_manifest_acceptance_gate(
                cohort="update",
                bundle_path=bundle_path,
                confirm_manifest_bundle_sha256=STAGE1_OWNER_BUNDLE_SHA256,
                confirm_owner_acceptance_id="owner-accept-001",
                live_update_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                live_create_manifest_sha256="MANIFEST_ABSENT",
                live_update_count=5,
                live_create_count=0,
                owner_acceptance_record_path=record_path,
                confirm_update_stage="stage1",
                confirm_stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                confirm_master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
                confirm_product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
                repo_root=ROOT,
                audit_dir=self.audit_dir,
                owner_acceptance_signature_path=sig_path,
            )

    def test_gate_rejects_commit_mismatch(self) -> None:
        bundle_path = self._stage_bundle_path()
        record_path = self._stage_record(commit_sha="b" * 40, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_manifest_acceptance_gate(
                cohort="update",
                bundle_path=bundle_path,
                confirm_manifest_bundle_sha256=STAGE1_OWNER_BUNDLE_SHA256,
                confirm_owner_acceptance_id="owner-accept-001",
                live_update_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                live_create_manifest_sha256="MANIFEST_ABSENT",
                live_update_count=5,
                live_create_count=0,
                owner_acceptance_record_path=record_path,
                confirm_update_stage="stage1",
                confirm_stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
                confirm_master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
                confirm_product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
                repo_root=ROOT,
                audit_dir=self.audit_dir,
                owner_acceptance_signature_path=sig_path,
            )

    def test_gate_accepts_valid_stage1_acceptance(self) -> None:
        bundle_path = self._stage_bundle_path()
        head = subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip()
        record_path = self._stage_record(commit_sha=head, bundle_sha=STAGE1_OWNER_BUNDLE_SHA256)
        sig_path = self._sign_record(record_path)
        assert_owner_manifest_acceptance_gate(
            cohort="update",
            bundle_path=bundle_path,
            confirm_manifest_bundle_sha256=STAGE1_OWNER_BUNDLE_SHA256,
            confirm_owner_acceptance_id="owner-accept-001",
            live_update_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            live_create_manifest_sha256="MANIFEST_ABSENT",
            live_update_count=5,
            live_create_count=0,
            owner_acceptance_record_path=record_path,
            confirm_update_stage="stage1",
            confirm_stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            confirm_master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
            confirm_product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
            repo_root=ROOT,
            audit_dir=self.audit_dir,
            owner_acceptance_signature_path=sig_path,
        )


if __name__ == "__main__":
    unittest.main()
