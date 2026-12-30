"""Verify the documented Torob v1 compact EdDSA JWT without new dependencies."""

from __future__ import annotations

import base64
import binascii
import json
import logging
import re
import time
from enum import StrEnum
from threading import Lock
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from app.core.logging import request_id_ctx_var

# Public verification key from the official Torob API Token Guide; not a secret.
TOROB_PUBLIC_KEY = b"""-----BEGIN PUBLIC KEY-----
MCowBQYDK2VwAyEAt6Mu4T0pBORY11W+QeM35UsmLO3vsf+6yKpFDEImFk0=
-----END PUBLIC KEY-----
"""
_SEGMENT = re.compile(r"[A-Za-z0-9_-]+\Z")
_LOG = logging.getLogger(__name__)
_LOG_INTERVAL_SECONDS = 30.0
_LOG_LOCK = Lock()


class AuthFailure(StrEnum):
    """Fixed diagnostic codes; never log a request-derived value."""

    HOST_COUNT = "host_count"
    HOST_MISMATCH = "host_mismatch"
    TOKEN_HEADER_MISSING = "token_header_missing"
    TOKEN_HEADER_DUPLICATE = "token_header_duplicate"
    VERSION_HEADER_MISSING = "version_header_missing"
    VERSION_HEADER_DUPLICATE = "version_header_duplicate"
    VERSION_UNSUPPORTED = "version_unsupported"
    AUDIENCE_UNCONFIGURED = "audience_unconfigured"
    TOKEN_FORMAT = "token_format"
    TOKEN_TOO_LONG = "token_too_long"
    JWT_HEADER_MALFORMED = "jwt_header_malformed"
    JWT_ALGORITHM = "jwt_algorithm"
    JWT_TYPE = "jwt_type"
    JWT_HEADER_VERSION = "jwt_header_version"
    JWT_UNSUPPORTED_HEADER = "jwt_unsupported_header"
    KEY_INVALID = "key_invalid"
    JWT_SIGNATURE_ENCODING = "jwt_signature_encoding"
    JWT_SIGNATURE_INVALID = "jwt_signature_invalid"
    JWT_PAYLOAD_MALFORMED = "jwt_payload_malformed"
    JWT_AUDIENCE_MISMATCH = "jwt_audience_mismatch"
    JWT_TIME_CLAIM_TYPE = "jwt_time_claim_type"
    JWT_TIME_WINDOW_INVALID = "jwt_time_window_invalid"
    JWT_NOT_YET_VALID = "jwt_not_yet_valid"
    JWT_EXPIRED = "jwt_expired"


_LAST_LOG: dict[AuthFailure, float] = {}


def record_auth_rejection(reason: AuthFailure) -> None:
    """Bound log volume per reason/process; no token, claims, headers, IP or request ID."""
    if not isinstance(reason, AuthFailure):
        raise TypeError("expected fixed authentication failure code")
    now = time.monotonic()
    with _LOG_LOCK:
        last = _LAST_LOG.get(reason)
        if last is not None and now - last < _LOG_INTERVAL_SECONDS:
            return
        _LAST_LOG[reason] = now
    # The standard log formatter includes an incoming, potentially user-controlled
    # request ID. Suppress it for this particular event as well.
    context = request_id_ctx_var.set("-")
    try:
        _LOG.warning("torob_auth_rejected reason=%s", reason.value)
    finally:
        request_id_ctx_var.reset(context)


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


def torob_token_rejection_reason(
    token: str,
    version: str,
    expected_audience: str,
    *,
    public_key_pem: bytes = TOROB_PUBLIC_KEY,
    now: float | None = None,
) -> AuthFailure | None:
    """Classify the same fail-closed checks without returning request data."""
    if version != "1":
        return AuthFailure.VERSION_UNSUPPORTED
    if not expected_audience:
        return AuthFailure.AUDIENCE_UNCONFIGURED
    if not isinstance(token, str):
        return AuthFailure.TOKEN_FORMAT
    if len(token) > 8192:
        return AuthFailure.TOKEN_TOO_LONG
    failure = AuthFailure.TOKEN_FORMAT
    try:
        protected, payload, signature = token.split(".")
        failure = AuthFailure.JWT_HEADER_MALFORMED
        header = _json_object(protected)
        if header.get("alg") != "EdDSA":
            return AuthFailure.JWT_ALGORITHM
        if header.get("typ") != "JWT":
            return AuthFailure.JWT_TYPE
        if type(header.get("v")) is not int or header["v"] != 1:
            return AuthFailure.JWT_HEADER_VERSION
        if "crit" in header or "b64" in header:
            return AuthFailure.JWT_UNSUPPORTED_HEADER
        failure = AuthFailure.KEY_INVALID
        key = serialization.load_pem_public_key(public_key_pem)
        if not isinstance(key, Ed25519PublicKey):
            return AuthFailure.KEY_INVALID
        failure = AuthFailure.JWT_SIGNATURE_ENCODING
        decoded_signature = _decode_segment(signature)
        failure = AuthFailure.JWT_SIGNATURE_INVALID
        key.verify(decoded_signature, f"{protected}.{payload}".encode("ascii"))
        failure = AuthFailure.JWT_PAYLOAD_MALFORMED
        claims = _json_object(payload)
        if claims.get("aud") != expected_audience:
            return AuthFailure.JWT_AUDIENCE_MISMATCH
        exp, nbf = claims.get("exp"), claims.get("nbf")
        if type(exp) is not int or type(nbf) is not int:
            return AuthFailure.JWT_TIME_CLAIM_TYPE
        failure = AuthFailure.JWT_TIME_WINDOW_INVALID
        instant = time.time() if now is None else now
        if nbf <= instant < exp and nbf < exp:
            return None
        if nbf >= exp:
            return AuthFailure.JWT_TIME_WINDOW_INVALID
        if instant < nbf:
            return AuthFailure.JWT_NOT_YET_VALID
        if instant >= exp:
            return AuthFailure.JWT_EXPIRED
        return AuthFailure.JWT_TIME_WINDOW_INVALID
    except (ValueError, TypeError, InvalidSignature, UnicodeError, binascii.Error, RecursionError):
        return failure


def verify_torob_token(
    token: str,
    version: str,
    expected_audience: str,
    *,
    public_key_pem: bytes = TOROB_PUBLIC_KEY,
    now: float | None = None,
) -> bool:
    """Preserve the documented fail-closed authentication decision."""
    reason = torob_token_rejection_reason(
        token, version, expected_audience, public_key_pem=public_key_pem, now=now
    )
    if reason is not None:
        record_auth_rejection(reason)
        return False
    return True
