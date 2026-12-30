"""Outbound Torob webhook protocol. Success means queued, not published."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import quote, unquote, urlsplit

import httpx

from app.services.torob.contract import (
    MAX_PRODUCT_ID,
    lookup_url,
    page_unique_for_product,
    public_origin,
)

WEBHOOK_URL = "https://api.torob.com/update/webhook/v1/"
MAX_BATCH = 100
MAX_RETRY_AFTER_SECONDS = 86400


@dataclass(frozen=True)
class Item:
    product_id: int
    page_url: str

    def wire(self) -> dict[str, str]:
        return {"page_unique": page_unique_for_product(self.product_id), "page_url": self.page_url}


@dataclass(frozen=True)
class Outcome:
    kind: Literal["accepted", "retry", "pause", "dead"]
    code: str
    retry_after: int = 0


def validate_item(item: Item, site_origin: str) -> None:
    origin = public_origin(site_origin)
    value = item.page_url
    if type(item.product_id) is not int or not 1 <= item.product_id <= MAX_PRODUCT_ID:
        raise ValueError("invalid product identity")
    if not isinstance(value, str) or not value.isascii() or len(value) > 1500:
        raise ValueError("invalid URL")
    if any(ord(c) < 33 or ord(c) == 127 for c in value):
        raise ValueError("invalid URL")
    parsed = urlsplit(value)
    if (
        f"{parsed.scheme}://{parsed.netloc}" != origin
        or parsed.query or parsed.fragment
        or lookup_url(value, origin) is None
        or parsed.path.endswith("/")
    ):
        raise ValueError("product URL must be canonical same-shop URL")
    raw_slug = parsed.path.removeprefix("/product/")
    if quote(unquote(raw_slug, errors="strict"), safe="") != raw_slug:
        raise ValueError("noncanonical URL encoding")
    target = lookup_url(value, origin)
    if target is not None and target[0] == "id" and target[1] != item.product_id:
        raise ValueError("numeric URL points to a different product")


def retry_after(value: str | None, now: datetime | None = None) -> int:
    if not value:
        return 0
    try:
        if value.isascii() and value.isdigit() and len(value) <= 10:
            seconds = int(value)
        else:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                return 0
            seconds = int((date - (now or datetime.now(UTC))).total_seconds()) + 1
        return min(MAX_RETRY_AFTER_SECONDS, max(0, seconds))
    except (ValueError, TypeError, OverflowError):
        return 0


def classify(status: int, body: bytes, retry_header: str | None = None) -> Outcome:
    wait = retry_after(retry_header)
    if status == 200:
        try:
            import json

            payload = json.loads(body)
            if isinstance(payload, dict) and payload.get("message") == "success":
                return Outcome("accepted", "accepted")
        except (ValueError, UnicodeError, RecursionError):
            pass
        return Outcome("retry", "invalid_success_payload", wait)
    if status in (401, 403):
        return Outcome("pause", f"http_{status}")
    if status == 429 or status in (408, 425) or 500 <= status <= 599:
        return Outcome("retry", f"http_{status}", wait)
    # Never follow a redirect with a credential. Preserve rejected rows for review.
    if 300 <= status <= 399:
        return Outcome("pause", "unexpected_redirect")
    if status == 400 or 400 <= status <= 499:
        return Outcome("dead", f"http_{status}")
    return Outcome("retry", "unexpected_status", wait)


async def send_webhook(
    items: tuple[Item, ...],
    *,
    token: str,
    site_origin: str,
    timeout_seconds: float,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Outcome:
    """Fixed destination; inject transport only for tests. Never return response body/secret."""
    if not 1 <= len(items) <= MAX_BATCH or len(set(items)) != len(items):
        return Outcome("dead", "invalid_batch")
    if not token or len(token) > 8192 or not token.isascii() or any(ord(c) < 33 or ord(c) == 127 for c in token):
        return Outcome("pause", "invalid_credential")
    if not 1 <= timeout_seconds <= 20:
        return Outcome("pause", "invalid_timeout")
    try:
        for item in items:
            validate_item(item, site_origin)
    except (ValueError, UnicodeError):
        return Outcome("dead", "invalid_item")
    try:
        async with asyncio.timeout(timeout_seconds):
            async with httpx.AsyncClient(
                timeout=timeout_seconds, follow_redirects=False, trust_env=False, transport=transport,
            ) as client:
                async with client.stream(
                    "POST", WEBHOOK_URL,
                    headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
                    json={"items": [item.wire() for item in items]},
                ) as response:
                    # Error bodies can contain arbitrary upstream text; do not retain them.
                    body = bytearray()
                    if response.status_code == 200:
                        async for chunk in response.aiter_bytes():
                            if len(body) + len(chunk) > 65536:
                                return Outcome("retry", "oversized_success_payload")
                            body.extend(chunk)
                    return classify(response.status_code, bytes(body), response.headers.get("Retry-After"))
    except (httpx.RequestError, TimeoutError):
        return Outcome("retry", "network_or_timeout")
