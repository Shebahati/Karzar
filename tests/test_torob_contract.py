"""Offline Torob wire and crypto tests — no DB or network needed."""

import base64
import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from app.core.logging import request_id_ctx_var
from app.services.torob import auth
from app.services.torob.auth import (
    TOROB_PUBLIC_KEY,
    AuthFailure,
    torob_token_rejection_reason,
    verify_torob_token,
)
from app.services.torob.contract import (
    TorobRequestError,
    integer_price,
    lookup_url,
    parse_request,
    public_origin,
)
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign(key, claims, header=None):
    if header is None:
        header = {"alg": "EdDSA", "typ": "JWT", "v": 1}
    data = f"{b64(json.dumps(header).encode())}.{b64(json.dumps(claims).encode())}"
    return f"{data}.{b64(key.sign(data.encode()))}"


class TorobAuthTest(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.pem = self.key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
        self.claims = {"aud": "api.karzartools.com", "nbf": 10, "exp": 100}

    def verified(self, token, version="1", audience="api.karzartools.com", now=50):
        return verify_torob_token(token, version, audience, public_key_pem=self.pem, now=now)

    def test_valid(self):
        self.assertTrue(self.verified(sign(self.key, self.claims)))
        self.assertIsNotNone(serialization.load_pem_public_key(TOROB_PUBLIC_KEY))

    def test_wrong_signature(self):
        self.assertFalse(self.verified(sign(Ed25519PrivateKey.generate(), self.claims)))

    def test_wrong_host_and_version(self):
        token = sign(self.key, self.claims)
        self.assertFalse(self.verified(token, audience="other.example"))
        self.assertFalse(self.verified(token, version="2"))

    def test_time_bounds(self):
        token = sign(self.key, self.claims)
        self.assertFalse(self.verified(token, now=9))
        self.assertTrue(self.verified(token, now=10))
        self.assertFalse(self.verified(token, now=100))

    def test_claim_shape(self):
        for update in ({"exp": True}, {"nbf": "10"}, {"aud": ["api.karzartools.com"]}, {"exp": 5}):
            self.assertFalse(self.verified(sign(self.key, self.claims | update)))
        self.assertFalse(self.verified(sign(self.key, {"aud": self.claims["aud"]})))

    def test_header_shape(self):
        for header in (
            {"alg": "none", "typ": "JWT", "v": 1},
            {"alg": "EdDSA", "typ": "JWT", "v": True},
            {"alg": "EdDSA", "typ": "JWT", "v": 1, "crit": ["bad"]},
        ):
            self.assertFalse(self.verified(sign(self.key, self.claims, header)))

    def test_malformed_and_duplicate(self):
        for token in ("", "a.b.c", "x." * 5000, "a=b.c.d"):
            self.assertFalse(self.verified(token))
        head = b64(b'{"alg":"EdDSA","typ":"JWT","v":1}')
        body = b64(b'{"aud":"api.karzartools.com","aud":"evil","exp":100,"nbf":10}')
        data = f"{head}.{body}"
        self.assertFalse(self.verified(f"{data}.{b64(self.key.sign(data.encode()))}"))

    def test_rejection_reason_classes(self):
        token = sign(self.key, self.claims)
        cases = [
            (token, "2", 50, AuthFailure.VERSION_UNSUPPORTED),
            ("not-a-jwt", "1", 50, AuthFailure.TOKEN_FORMAT),
            ("a" * 8193, "1", 50, AuthFailure.TOKEN_TOO_LONG),
            ("a.b.c", "1", 50, AuthFailure.JWT_HEADER_MALFORMED),
            (sign(self.key, self.claims, {"alg": "none"}), "1", 50, AuthFailure.JWT_ALGORITHM),
            (sign(self.key, self.claims, {"alg": "EdDSA", "v": 1}), "1", 50, AuthFailure.JWT_TYPE),
            (sign(self.key, self.claims, {"alg": "EdDSA", "typ": "JWT", "v": "1"}), "1", 50,
             AuthFailure.JWT_HEADER_VERSION),
            (sign(self.key, self.claims, {"alg": "EdDSA", "typ": "JWT", "v": 1, "crit": []}), "1", 50,
             AuthFailure.JWT_UNSUPPORTED_HEADER),
            (sign(Ed25519PrivateKey.generate(), self.claims), "1", 50, AuthFailure.JWT_SIGNATURE_INVALID),
            (sign(self.key, self.claims | {"aud": "other.example"}), "1", 50, AuthFailure.JWT_AUDIENCE_MISMATCH),
            (sign(self.key, self.claims | {"nbf": "10"}), "1", 50, AuthFailure.JWT_TIME_CLAIM_TYPE),
            (sign(self.key, self.claims | {"exp": 5}), "1", 50, AuthFailure.JWT_TIME_WINDOW_INVALID),
            (token, "1", 9, AuthFailure.JWT_NOT_YET_VALID),
            (token, "1", 100, AuthFailure.JWT_EXPIRED),
            (token, "1", 50, None),
        ]
        for raw, version, now, reason in cases:
            with self.subTest(reason=reason):
                actual = torob_token_rejection_reason(
                    raw, version, "api.karzartools.com", public_key_pem=self.pem, now=now
                )
                self.assertEqual(actual, reason)
                self.assertEqual(self.verified(raw, version=version, now=now), reason is None)

    def test_rejection_log_only_fixed_code_and_rate_limited(self):
        rejected = sign(self.key, self.claims | {"aud": "DO_NOT_LOG_CLAIM"})
        marker = request_id_ctx_var.set("DO_NOT_LOG_REQUEST_ID")
        captured = []

        def capture(*args):
            captured.append((args, request_id_ctx_var.get()))

        try:
            with (
                patch.object(auth, "_LAST_LOG", {}),
                patch.object(auth.time, "monotonic", side_effect=[10, 11, 41]),
                patch.object(auth._LOG, "warning", side_effect=capture),
            ):
                self.assertFalse(self.verified(rejected))
                self.assertFalse(self.verified(rejected))
                self.assertFalse(self.verified(rejected))
            self.assertEqual(request_id_ctx_var.get(), "DO_NOT_LOG_REQUEST_ID")
            self.assertEqual(captured, [
                (("torob_auth_rejected reason=%s", "jwt_audience_mismatch"), "-"),
                (("torob_auth_rejected reason=%s", "jwt_audience_mismatch"), "-"),
            ])
        finally:
            request_id_ctx_var.reset(marker)


class TorobRequestTest(unittest.TestCase):
    def test_all_modes(self):
        self.assertEqual(parse_request(b'{"page_urls":["https://a.com/product/a"]}').mode, "urls")
        self.assertEqual(parse_request(b'{"page_uniques":["1","1"]}').values, ("1",))
        self.assertEqual(parse_request(b'{"page":2,"sort":"date_updated_desc"}').page, 2)
        self.assertEqual(parse_request(b'{"sort":"product_id_desc"}').mode, "cursor")
        self.assertEqual(parse_request(b'{"cursor":"12345","sort":"product_id_desc"}').cursor, 12345)

    def test_bad_requests(self):
        for raw in (
            b"{}", b"null", b"[]", b"{bad", b'{"page":1}', b'{"sort":"date_added_desc"}',
            b'{"page":true,"sort":"date_added_desc"}',
            b'{"page":0,"sort":"date_added_desc"}',
            b'{"page":1,"sort":"date_added_desc","limit":100}',
            b'{"page_uniques":[]}', b'{"page_urls":[12]}',
            b'{"page_uniques":["1"],"page_urls":["a"]}',
            b'{"sort":"product_id_desc","cursor":1}',
            b'{"sort":"product_id_desc","cursor":"0"}',
            b'{"page":1,"page":2,"sort":"date_added_desc"}',
        ):
            with self.subTest(raw=raw):
                with self.assertRaises(TorobRequestError):
                    parse_request(raw)

    def test_urls_and_origin(self):
        origin = "https://www.karzartools.com"
        self.assertEqual(lookup_url(origin + "/product/a-1?utm_source=torob", origin), ("slug", "a-1"))
        self.assertEqual(lookup_url("http://karzartools.com/product/0012/", origin), ("id", 12))
        self.assertEqual(lookup_url(origin + "/product/%DA%A9", origin), ("slug", "ک"))
        for raw in ("https://evil.com/product/a", origin + "/product/a%2Fb",
                    "https://evil@www.karzartools.com/product/a", origin + "/brands/a"):
            self.assertIsNone(lookup_url(raw, origin))
        with self.assertRaises(ValueError):
            public_origin("https://karzartools.com/path")

    def test_toman(self):
        self.assertEqual(integer_price(Decimal("1250000.00")), 1250000)
        for value in (None, Decimal(0), Decimal(-1), Decimal("1.2"), Decimal("NaN")):
            self.assertIsNone(integer_price(value))
