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
from catalog_target.sales_wave_apply import ApplyAbort  # noqa: E402


class OwnerAcceptanceSignatureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        self.key = self.tmp / "owner_ed25519"
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-f", str(self.key), "-N", "", "-C", "karzar-owner@test"],
            check=True,
            capture_output=True,
        )
        b64 = self.key.with_suffix(self.key.suffix + ".pub").read_text().split()[1]
        self.principal = "karzar-owner@test"
        self.allowed = self.tmp / "allowed"
        self.allowed.write_text(
            f'{self.principal} namespaces="{OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE}" '
            f"ssh-ed25519 {b64}\n",
            encoding="utf-8",
        )

    def _sign_record(self, record_path: Path) -> Path:
        sig_path = record_path.with_suffix(record_path.suffix + ".sig")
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

    def test_valid_signature_verifies(self) -> None:
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha="bundle")
        sig_path = self._sign_record(record_path)
        assert_owner_acceptance_detached_signature(
            record_path=record_path,
            signature_path=sig_path,
            allowed_signers_path=self.allowed,
            expected_principal=self.principal,
        )

    def test_modified_record_rejected(self) -> None:
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha="bundle")
        sig_path = self._sign_record(record_path)
        record_path.write_text(record_path.read_text() + " ", encoding="utf-8")
        with self.assertRaises(ApplyAbort):
            assert_owner_acceptance_detached_signature(
                record_path=record_path,
                signature_path=sig_path,
                allowed_signers_path=self.allowed,
                expected_principal=self.principal,
            )

    def test_wrong_principal_rejected(self) -> None:
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha="bundle")
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_acceptance_detached_signature(
                record_path=record_path,
                signature_path=sig_path,
                allowed_signers_path=self.allowed,
                expected_principal="attacker@evil",
            )

    def test_unauthorized_key_rejected(self) -> None:
        other_key = self.tmp / "other"
        subprocess.run(
            ["ssh-keygen", "-t", "ed25519", "-f", str(other_key), "-N", "", "-C", "other"],
            check=True,
            capture_output=True,
        )
        record_path = self._stage_record(commit_sha="a" * 40, bundle_sha="bundle")
        sig_path = self.tmp / "bad.sig"
        subprocess.run(
            [
                "ssh-keygen",
                "-Y",
                "sign",
                "-f",
                str(other_key),
                "-n",
                OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE,
                str(record_path),
            ],
            check=True,
            capture_output=True,
            input=b"y\n",
        )
        other_sig = Path(str(record_path) + ".sig")
        other_sig.rename(sig_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_acceptance_detached_signature(
                record_path=record_path,
                signature_path=sig_path,
                allowed_signers_path=self.allowed,
                expected_principal=self.principal,
            )

    def test_gate_rejects_commit_mismatch(self) -> None:
        bundle = build_update_stage_owner_bundle(
            update_stage="stage1",
            master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
            stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            ledger_manifest_sha256="led",
            expected_update_count=5,
            product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
        )
        bundle_path = self.tmp / "bundle.json"
        bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
        record_path = self._stage_record(
            commit_sha="b" * 40,
            bundle_sha=bundle["manifest_bundle_sha256"],
        )
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_manifest_acceptance_gate(
                cohort="update",
                bundle_path=bundle_path,
                confirm_manifest_bundle_sha256=bundle["manifest_bundle_sha256"],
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
                owner_acceptance_signature_path=sig_path,
                owner_acceptance_allowed_signers_path=self.allowed,
            )

    def test_gate_rejects_manifest_digest_tamper(self) -> None:
        bundle = build_update_stage_owner_bundle(
            update_stage="stage1",
            master_update_manifest_sha256="7a92ad9d458c9faec7365261b4ac19511900a40e7ba71459cb83283c2eb23379",
            stage_manifest_sha256="ae82e5bb9ebed1508df97797795f6df5440944663a4e891618b7fa8ad0f1abb2",
            ledger_manifest_sha256="led",
            expected_update_count=5,
            product_id_allowlist_sha256="35938403625ba747ae4b9909f330f335a68efcad0b5bddd5eed4bf0c6ebfe0da",
        )
        bundle_path = self.tmp / "bundle.json"
        bundle_path.write_text(json.dumps(bundle), encoding="utf-8")
        record_path = self._stage_record(
            commit_sha=subprocess.check_output(["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True).strip(),
            bundle_sha="deadbeef" * 8,
        )
        sig_path = self._sign_record(record_path)
        with self.assertRaises(ApplyAbort):
            assert_owner_manifest_acceptance_gate(
                cohort="update",
                bundle_path=bundle_path,
                confirm_manifest_bundle_sha256=bundle["manifest_bundle_sha256"],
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
                owner_acceptance_signature_path=sig_path,
                owner_acceptance_allowed_signers_path=self.allowed,
            )


if __name__ == "__main__":
    unittest.main()
