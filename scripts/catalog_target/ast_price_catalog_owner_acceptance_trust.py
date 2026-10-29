"""Pinned owner trust anchor for acceptance signatures (operator cannot substitute keys)."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from catalog_target.ast_price_catalog_owner_acceptance_signature import (
    OWNER_ACCEPTANCE_ALLOWED_SIGNERS_FILENAME,
)
from catalog_target.sales_wave_apply import ApplyAbort

OWNER_ACCEPTANCE_TRUST_ANCHOR_FILENAME = "OWNER_ACCEPTANCE_TRUST_ANCHOR.json"
CANONICAL_ALLOWED_SIGNERS_REL = f"sanitized/{OWNER_ACCEPTANCE_ALLOWED_SIGNERS_FILENAME}"

PINNED_OWNER_PRINCIPAL = "karzar-owner@production"
PINNED_OWNER_PUBLIC_KEY_FINGERPRINT_SHA256 = (
    "SHA256:VqUwuVKundt7mjLWDcaMj9d6NDQgpRai0h2w415E2b8"
)

VERIFIER_MODULE_REL_PATHS: tuple[str, ...] = (
    "scripts/catalog_target/ast_price_catalog_owner_acceptance_signature.py",
    "scripts/catalog_target/ast_price_catalog_owner_acceptance_trust.py",
    "scripts/catalog_target/ast_price_catalog_manifest_acceptance.py",
    "scripts/catalog_target/ast_price_catalog_git_identity.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_allowed_signers_path(audit_dir: Path) -> Path:
    return (audit_dir / CANONICAL_ALLOWED_SIGNERS_REL).resolve()


def _openssh_line_from_allowed_signers(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(
            r"^(?P<principal>[^ \t]+)\s+"
            r'namespaces="(?P<namespace>[^"]+)"\s+'
            r"(?P<keytype>ssh-\S+)\s+(?P<keydata>\S+)",
            stripped,
        )
        if not match:
            raise ApplyAbort("owner_acceptance_allowed_signers_parse_error")
        return f"{match.group('keytype')} {match.group('keydata')}"
    raise ApplyAbort("owner_acceptance_allowed_signers_empty")


def fingerprint_sha256_for_openssh_public_key(openssh_line: str) -> str:
    proc = subprocess.run(
        ["ssh-keygen", "-lf", "-"],
        input=f"{openssh_line.strip()}\n",
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise ApplyAbort("owner_acceptance_public_key_fingerprint_failed")
    token = (proc.stdout or "").strip().split()
    for part in token:
        if part.startswith("SHA256:"):
            return part
    raise ApplyAbort("owner_acceptance_public_key_fingerprint_parse_failed")


def assert_pinned_owner_public_key_fingerprint(allowed_signers_path: Path) -> str:
    openssh_line = _openssh_line_from_allowed_signers(allowed_signers_path)
    fingerprint = fingerprint_sha256_for_openssh_public_key(openssh_line)
    if fingerprint != PINNED_OWNER_PUBLIC_KEY_FINGERPRINT_SHA256:
        raise ApplyAbort("owner_acceptance_pinned_public_key_fingerprint_mismatch")
    return fingerprint


def load_trust_anchor(audit_dir: Path) -> dict[str, Any]:
    path = audit_dir / "sanitized" / OWNER_ACCEPTANCE_TRUST_ANCHOR_FILENAME
    if not path.is_file():
        raise ApplyAbort("missing_owner_acceptance_trust_anchor")
    return json.loads(path.read_text(encoding="utf-8"))


def assert_owner_acceptance_trust_anchor(
    *,
    audit_dir: Path,
    repo_root: Path,
    operator_supplied_allowed_signers: Path | None = None,
) -> Path:
    """Resolve pinned allowed_signers; reject operator path substitution."""
    pinned = canonical_allowed_signers_path(audit_dir)
    if not pinned.is_file():
        raise ApplyAbort("missing_owner_acceptance_allowed_signers")
    if operator_supplied_allowed_signers is not None:
        try:
            supplied = operator_supplied_allowed_signers.resolve()
        except OSError:
            raise ApplyAbort("owner_acceptance_allowed_signers_substitution_rejected") from None
        if supplied != pinned:
            raise ApplyAbort("owner_acceptance_allowed_signers_substitution_rejected")

    anchor = load_trust_anchor(audit_dir)
    rel = str(anchor.get("allowed_signers_relpath") or "").strip()
    if rel != CANONICAL_ALLOWED_SIGNERS_REL:
        raise ApplyAbort("owner_acceptance_trust_anchor_allowed_signers_relpath_invalid")

    expected_allowed_sha = str(anchor.get("allowed_signers_sha256") or "").strip()
    if len(expected_allowed_sha) != 64:
        raise ApplyAbort("owner_acceptance_trust_anchor_allowed_signers_sha256_missing")
    live_allowed_sha = sha256_file(pinned)
    if live_allowed_sha != expected_allowed_sha:
        raise ApplyAbort("owner_acceptance_allowed_signers_trust_anchor_mismatch")

    live_fingerprint = fingerprint_sha256_for_openssh_public_key(
        _openssh_line_from_allowed_signers(pinned)
    )
    expected_fingerprint = str(anchor.get("pinned_owner_public_key_fingerprint_sha256") or "").strip()
    if expected_fingerprint:
        if expected_fingerprint != live_fingerprint:
            raise ApplyAbort("owner_acceptance_trust_anchor_fingerprint_mismatch")
        if live_fingerprint != PINNED_OWNER_PUBLIC_KEY_FINGERPRINT_SHA256:
            raise ApplyAbort("owner_acceptance_pinned_public_key_fingerprint_mismatch")
        expected_principal = str(anchor.get("pinned_owner_principal") or "").strip()
        if expected_principal != PINNED_OWNER_PRINCIPAL:
            raise ApplyAbort("owner_acceptance_trust_anchor_principal_mismatch")

    modules = anchor.get("owner_verifier_modules") or []
    if not isinstance(modules, list) or not modules:
        raise ApplyAbort("owner_acceptance_trust_anchor_verifier_modules_missing")
    expected_by_rel = {
        str(item.get("relpath") or "").strip(): str(item.get("sha256") or "").strip()
        for item in modules
        if isinstance(item, dict)
    }
    for rel_path in VERIFIER_MODULE_REL_PATHS:
        expected = expected_by_rel.get(rel_path, "")
        if len(expected) != 64:
            raise ApplyAbort(f"owner_acceptance_trust_anchor_module_sha256_missing:{rel_path}")
        module_path = (repo_root / rel_path).resolve()
        if not module_path.is_file():
            raise ApplyAbort(f"owner_acceptance_verifier_module_missing:{rel_path}")
        if sha256_file(module_path) != expected:
            raise ApplyAbort("owner_acceptance_source_integrity_mismatch")

    status = str(anchor.get("trust_anchor_status") or "").strip()
    if status not in {"APPROVED_FOR_OWNER_KEY_PINNING", "OWNER_PUBLIC_KEY_PINNED"}:
        raise ApplyAbort("owner_acceptance_trust_anchor_not_approved")

    return pinned


def build_trust_anchor_payload(
    *,
    audit_dir: Path,
    repo_root: Path,
) -> dict[str, Any]:
    allowed_path = canonical_allowed_signers_path(audit_dir)
    modules = [
        {"relpath": rel, "sha256": sha256_file(repo_root / rel)} for rel in VERIFIER_MODULE_REL_PATHS
    ]
    fingerprint = ""
    status = "APPROVED_FOR_OWNER_KEY_PINNING"
    if allowed_path.is_file():
        try:
            live = fingerprint_sha256_for_openssh_public_key(
                _openssh_line_from_allowed_signers(allowed_path)
            )
            if live == PINNED_OWNER_PUBLIC_KEY_FINGERPRINT_SHA256:
                fingerprint = live
                status = "OWNER_PUBLIC_KEY_PINNED"
        except ApplyAbort:
            fingerprint = ""
    return {
        "trust_anchor_schema_version": "1",
        "update_stage": "stage1",
        "trust_anchor_status": status,
        "allowed_signers_relpath": CANONICAL_ALLOWED_SIGNERS_REL,
        "allowed_signers_sha256": sha256_file(allowed_path) if allowed_path.is_file() else "",
        "pinned_owner_principal": PINNED_OWNER_PRINCIPAL,
        "pinned_owner_public_key_fingerprint_sha256": fingerprint,
        "owner_verifier_modules": modules,
        "financial_review_commit_sha": "65fdc144d42a9f66e9c286c4d0a23d441b4be04f",
        "notes": (
            "Operator cannot pass alternate allowed_signers paths. "
            "Owner pubkey fingerprint is verified at APPLY against pinned trust anchor."
        ),
    }
