"""Offline Torob wire and crypto tests — no DB or network needed."""

import base64
import json
import unittest
from decimal import Decimal

from app.services.torob.auth import TOROB_PUBLIC_KEY, verify_torob_token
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
