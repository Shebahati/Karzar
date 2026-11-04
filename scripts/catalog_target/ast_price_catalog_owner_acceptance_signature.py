"""OpenSSH PROTOCOL.sshsig detached signature verification for owner acceptance records."""

from __future__ import annotations

import base64
import hashlib
import re
import struct
from pathlib import Path
from typing import Any

from catalog_target.sales_wave_apply import ApplyAbort

OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE = "karzar-owner-acceptance@v1"
OWNER_ACCEPTANCE_ALLOWED_SIGNERS_FILENAME = "OWNER_ACCEPTANCE_ALLOWED_SIGNERS"
DEFAULT_SIGNATURE_SUFFIX = ".sig"

_ARMOR_BEGIN = "-----BEGIN SSH SIGNATURE-----"
_ARMOR_END = "-----END SSH SIGNATURE-----"
_MAGIC = b"SSHSIG"


def _ssh_string(payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + payload


def _read_ssh_string(data: bytes, offset: int) -> tuple[bytes, int]:
    if offset + 4 > len(data):
        raise ValueError("truncated_ssh_string_length")
    length = struct.unpack(">I", data[offset : offset + 4])[0]
    offset += 4
    end = offset + length
    if end > len(data):
        raise ValueError("truncated_ssh_string_body")
    return data[offset:end], end


def _decode_armored_signature(path: Path) -> bytes:
    raw = path.read_text(encoding="utf-8")
    if not raw.strip().startswith(_ARMOR_BEGIN):
        raise ApplyAbort("owner_acceptance_signature_missing_armor_header")
    body = []
    for line in raw.splitlines():
        if line.startswith(_ARMOR_BEGIN) or line.startswith(_ARMOR_END):
            continue
        stripped = line.strip()
        if stripped:
            body.append(stripped)
    try:
        return base64.b64decode("".join(body), validate=True)
    except Exception:
        raise ApplyAbort("owner_acceptance_signature_armor_decode_failed") from None


def _parse_signature_blob(blob: bytes) -> dict[str, Any]:
    if not blob.startswith(_MAGIC):
        raise ApplyAbort("owner_acceptance_signature_bad_magic")
    offset = len(_MAGIC)
    if offset + 4 > len(blob):
        raise ApplyAbort("owner_acceptance_signature_truncated")
    version = struct.unpack(">I", blob[offset : offset + 4])[0]
    offset += 4
    if version != 1:
        raise ApplyAbort(f"owner_acceptance_signature_unsupported_version:{version}")
    public_key_wire, offset = _read_ssh_string(blob, offset)
    namespace_bytes, offset = _read_ssh_string(blob, offset)
    _reserved, offset = _read_ssh_string(blob, offset)
    hash_algorithm_bytes, offset = _read_ssh_string(blob, offset)
    signature_wire, offset = _read_ssh_string(blob, offset)
    if offset != len(blob):
        raise ApplyAbort("owner_acceptance_signature_trailing_bytes")
    namespace = namespace_bytes.decode("utf-8")
    hash_algorithm = hash_algorithm_bytes.decode("utf-8")
    if hash_algorithm not in {"sha256", "sha512"}:
        raise ApplyAbort(f"owner_acceptance_signature_unsupported_hash:{hash_algorithm}")
    return {
        "namespace": namespace,
        "hash_algorithm": hash_algorithm,
        "public_key_wire": public_key_wire,
        "signature_wire": signature_wire,
    }


def _hash_file(path: Path, algorithm: str) -> bytes:
    hasher = hashlib.new(algorithm)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.digest()


def _sshsig_signed_message(namespace: str, hash_algorithm: str, file_digest: bytes) -> bytes:
    return (
        _MAGIC
        + _ssh_string(namespace.encode("utf-8"))
        + _ssh_string(b"")
        + _ssh_string(hash_algorithm.encode("utf-8"))
        + _ssh_string(file_digest)
    )


def _load_allowed_signers(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        raise ApplyAbort("missing_owner_acceptance_allowed_signers")
    entries: list[dict[str, str]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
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
            raise ApplyAbort(f"owner_acceptance_allowed_signers_parse_error:line_{line_no}")
        entries.append(
            {
                "principal": match.group("principal"),
                "namespace": match.group("namespace"),
                "keytype": match.group("keytype"),
                "keydata": match.group("keydata"),
                "line": stripped,
            }
        )
    if not entries:
        raise ApplyAbort("owner_acceptance_allowed_signers_empty")
    return entries


def _openssh_public_key_line(entry: dict[str, str]) -> str:
    return f"{entry['keytype']} {entry['keydata']}"


def _ed25519_public_key_from_ssh_wire(wire: bytes) -> Any:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    algorithm, offset = _read_ssh_string(wire, 0)
    if algorithm != b"ssh-ed25519":
        raise ApplyAbort("owner_acceptance_signature_requires_ed25519")
    key_bytes, offset = _read_ssh_string(wire, offset)
    if offset != len(wire) or len(key_bytes) != 32:
        raise ApplyAbort("owner_acceptance_signature_public_key_invalid")
    return Ed25519PublicKey.from_public_bytes(key_bytes)


def _principal_authorized(
    entries: list[dict[str, str]],
    *,
    principal: str,
    namespace: str,
    public_key_wire: bytes,
) -> bool:
    from cryptography.hazmat.primitives.serialization import (
        Encoding,
        PublicFormat,
        load_ssh_public_key,
    )

    try:
        sig_key = _ed25519_public_key_from_ssh_wire(public_key_wire)
        sig_wire = sig_key.public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH)
    except ApplyAbort:
        raise
    except Exception:
        raise ApplyAbort("owner_acceptance_signature_public_key_invalid") from None

    for entry in entries:
        if entry["namespace"] != namespace:
            continue
        if principal != entry["principal"]:
            continue
        try:
            pinned = load_ssh_public_key(_openssh_public_key_line(entry).encode("utf-8"))
            pinned_wire = pinned.public_bytes(Encoding.OpenSSH, PublicFormat.OpenSSH)
        except Exception:
            continue
        if pinned_wire == sig_wire:
            return True
    return False


def assert_owner_acceptance_detached_signature(
    *,
    record_path: Path,
    signature_path: Path,
    allowed_signers_path: Path,
    expected_principal: str,
    expected_namespace: str = OWNER_ACCEPTANCE_SIGNATURE_NAMESPACE,
) -> None:
    """Verify OpenSSH armored detached signature over exact record file bytes."""
    if not record_path.is_file():
        raise ApplyAbort("missing_owner_acceptance_record")
    if not signature_path.is_file():
        raise ApplyAbort("missing_owner_acceptance_signature")
    principal = (expected_principal or "").strip()
    if not principal:
        raise ApplyAbort("missing_owner_acceptance_signature_principal")

    entries = _load_allowed_signers(allowed_signers_path)
    parsed = _parse_signature_blob(_decode_armored_signature(signature_path))
    namespace = str(parsed["namespace"])
    if namespace != expected_namespace:
        raise ApplyAbort("owner_acceptance_signature_namespace_mismatch")
    if not _principal_authorized(
        entries,
        principal=principal,
        namespace=namespace,
        public_key_wire=parsed["public_key_wire"],
    ):
        raise ApplyAbort("owner_acceptance_signature_unauthorized_key_or_principal")

    hash_algorithm = str(parsed["hash_algorithm"])
    file_digest = _hash_file(record_path, hash_algorithm)
    message = _sshsig_signed_message(namespace, hash_algorithm, file_digest)

    public_key = _ed25519_public_key_from_ssh_wire(parsed["public_key_wire"])
    algorithm, sig_offset = _read_ssh_string(parsed["signature_wire"], 0)
    if algorithm != b"ssh-ed25519":
        raise ApplyAbort("owner_acceptance_signature_requires_ed25519")
    signature_body, sig_offset = _read_ssh_string(parsed["signature_wire"], sig_offset)
    if sig_offset != len(parsed["signature_wire"]) or len(signature_body) != 64:
        raise ApplyAbort("owner_acceptance_signature_malformed_ed25519_blob")
    try:
        public_key.verify(signature_body, message)
    except Exception:
        raise ApplyAbort("owner_acceptance_signature_verification_failed") from None


def default_signature_path_for_record(record_path: Path) -> Path:
    return record_path.with_name(record_path.name + DEFAULT_SIGNATURE_SUFFIX)
