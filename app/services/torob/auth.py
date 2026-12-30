"""Verify the documented Torob v1 compact EdDSA JWT without new dependencies."""

from __future__ import annotations

import base64
import binascii
import json
import re
import time
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

# Public verification key from the official Torob API Token Guide; not a secret.
TOROB_PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAt6Mu4T0pBORY11W+QeM35UsmLO3vsf+6yKpFDEImFk0=
-----END PUBLIC KEY-----
"""
_SEGMENT = re.compile(r"[A-Za-z0-9_-]+\Z")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _decode_segment(segment: str) -> bytes:
    if not _SEGMENT.fullmatch(segment):
        raise ValueError("invalid base64url")
    decoded = base64.b64decode(segment + "=" * (-len(segment) % 4), altchars=b"-_", validate=True)
    if base64.urlsafe_b64encode(decoded).rstrip(b"=").decode("ascii") != segment:
        raise ValueError("noncanonical base64url")
    return decoded


def _json_object(segment: str) -> dict[str, Any]:
    obj = json.loads(_decode_segment(segment).decode("utf-8"), object_pairs_hook=_unique_object)
    if not isinstance(obj, dict):
        raise ValueError("non-object")
    return obj


def verify_torob_token(
    token: str,
    version: str,
    expected_audience: str,
    *,
    public_key_pem: bytes = TOROB_PUBLIC_KEY,
    now: float | None = None,
) -> bool:
    """Fail closed on every invalid header, signature, audience or time claim.

    The key override is for synthetic unit fixtures only; request inputs cannot choose a key.
    """
    if version != "1" or not expected_audience or not isinstance(token, str) or len(token) > 8192:
        return False
    try:
        protected, payload, signature = token.split(".")
        header = _json_object(protected)
        if (
            header.get("alg") != "EdDSA"
            or header.get("typ") != "JWT"
            or type(header.get("v")) is not int
            or header["v"] != 1
            or "crit" in header
            or "b64" in header
        ):
            return False
        key = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(key, Ed25519PublicKey):
            return False
        key.verify(_decode_segment(signature), f"{protected}.{payload}".encode("ascii"))
        claims = _json_object(payload)
        if claims.get("aud") != expected_audience:
            return False
        exp, nbf = claims.get("exp"), claims.get("nbf")
        if type(exp) is not int or type(nbf) is not int:
            return False
        instant = time.time() if now is None else now
        return nbf <= instant < exp and nbf < exp
    except (ValueError, TypeError, InvalidSignature, UnicodeError, binascii.Error, RecursionError):
        return False
