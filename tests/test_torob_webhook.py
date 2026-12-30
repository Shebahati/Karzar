"""Offline Torob webhook protocol — all HTTP goes to MockTransport."""

import json
import unittest
from datetime import UTC, datetime

import httpx
from app.services.torob.webhook import (
    WEBHOOK_URL,
    Item,
    Outcome,
    classify,
    retry_after,
    send_webhook,
    validate_item,
)

ORIGIN = "https://www.karzartools.com"
ITEM = Item(17, ORIGIN + "/product/abc")


class WebhookTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_wire_request_and_success(self):
        def handler(request):
            self.assertEqual(str(request.url), WEBHOOK_URL)
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.headers["Authorization"], "Bearer synthetic-test-token")
            self.assertEqual(json.loads(request.content), {"items": [{"page_unique": "17", "page_url": ITEM.page_url}]})
            return httpx.Response(200, json={"message": "success"})
        outcome = await send_webhook((ITEM,), token="synthetic-test-token", site_origin=ORIGIN, timeout_seconds=2, transport=httpx.MockTransport(handler))
        self.assertEqual(outcome, Outcome("accepted", "accepted"))

    async def test_redirect_never_followed(self):
        calls = []
        def handler(request):
            calls.append(str(request.url))
            return httpx.Response(302, headers={"Location": "https://elsewhere.invalid/"})
        outcome = await send_webhook((ITEM,), token="fake", site_origin=ORIGIN, timeout_seconds=2, transport=httpx.MockTransport(handler))
        self.assertEqual(calls, [WEBHOOK_URL])
        self.assertEqual(outcome.kind, "pause")

    async def test_network_and_invalid_payload(self):
        def handler(request):
            raise httpx.ConnectError("network fixture", request=request)
        outcome = await send_webhook((ITEM,), token="fake", site_origin=ORIGIN, timeout_seconds=2, transport=httpx.MockTransport(handler))
        self.assertEqual(outcome, Outcome("retry", "network_or_timeout"))
        self.assertEqual(classify(200, b'{"ok":true}').kind, "retry")

    async def test_bad_items_no_http(self):
        def handler(_):
            self.fail("HTTP must not happen")
        transport = httpx.MockTransport(handler)
        for items in ((), (ITEM, ITEM), (Item(17, "https://evil.invalid/product/a"),), (Item(17, ORIGIN + "/product/19"),)):
            result = await send_webhook(items, token="fake", site_origin=ORIGIN, timeout_seconds=2, transport=transport)
            self.assertEqual(result.kind, "dead")
        result = await send_webhook((ITEM,), token="", site_origin=ORIGIN, timeout_seconds=2, transport=transport)
        self.assertEqual(result.kind, "pause")

    def test_outcome_classification(self):
        self.assertEqual(classify(401, b"secret").kind, "pause")
        self.assertEqual(classify(403, b"secret").kind, "pause")
        self.assertEqual(classify(400, b"secret").kind, "dead")
        self.assertEqual(classify(429, b"", "120"), Outcome("retry", "http_429", 120))
        self.assertEqual(classify(503, b"").kind, "retry")
        self.assertEqual(retry_after("Tue, 29 Dec 2026 10:02:00 GMT", datetime(2026, 12, 29, 10, 0, tzinfo=UTC)), 121)

    def test_item_validation(self):
        validate_item(ITEM, ORIGIN)
        for url in (ORIGIN + "/product/a?x=1", ORIGIN + "/product/a#x", ORIGIN + "/product/a%2Fb", ORIGIN + "/product/a/", ORIGIN + "/other/"):
            with self.assertRaises(ValueError):
                validate_item(Item(17, url), ORIGIN)

    async def test_preserve_old_identity_across_urls(self):
        items = (
            Item(3474, ORIGIN + "/product/old"),
            Item(3474, ORIGIN + "/product/renamed"),
            Item(6533, ORIGIN + "/product/last-known"),
            Item(3647, ORIGIN + "/product/mixed-case-id"),
        )
        def handler(request):
            self.assertEqual(json.loads(request.content), {"items": [
                {"page_unique": "1106-1002", "page_url": items[0].page_url},
                {"page_unique": "1106-1002", "page_url": items[1].page_url},
                {"page_unique": "CBN-DR230", "page_url": items[2].page_url},
                {"page_unique": "3647_oldpWTkmE", "page_url": items[3].page_url},
            ]})
            return httpx.Response(200, json={"message": "success"})
        result = await send_webhook(
            items, token="fixture", site_origin=ORIGIN, timeout_seconds=2,
            transport=httpx.MockTransport(handler),
        )
        self.assertEqual(result, Outcome("accepted", "accepted"))
