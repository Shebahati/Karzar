"""Strict, dependency-light request parsing and canonical product lookup."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal
from urllib.parse import unquote, urlsplit

PAGE_SIZE = 100
# Operational ceilings for authenticated requests, subject to Torob confirmation.
MAX_LOOKUPS = 1000
MAX_PAGE = 100000
MAX_PRODUCT_ID = 2_147_483_647
SORTS = frozenset({"date_added_desc", "date_updated_desc", "product_id_desc"})
_ID = re.compile(r"[1-9][0-9]{0,9}\Z")


class TorobRequestError(ValueError):
    """Client input error, reported as HTTP 400."""


@dataclass(frozen=True)
class Query:
    mode: Literal["urls", "uniques", "page", "cursor"]
    values: tuple[str, ...] = ()
    sort: str = "product_id_desc"
    page: int | None = None
    cursor: int | None = None


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise TorobRequestError("duplicate request field")
        out[key] = value
    return out


def _constant(_: str) -> None:
    raise TorobRequestError("invalid JSON value")


def _id(value: str) -> int | None:
    if isinstance(value, str) and _ID.fullmatch(value):
        amount = int(value)
        if amount <= MAX_PRODUCT_ID:
            return amount
    return None


def product_id(value: str) -> int | None:
    return _id(value)


def parse_request(raw: bytes) -> Query:
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=_object, parse_constant=_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise TorobRequestError("invalid JSON request") from exc
    if not isinstance(obj, dict):
        raise TorobRequestError("request must be an object")
    keys = set(obj)
    for field, mode, maxlength in (("page_urls", "urls", 1500), ("page_uniques", "uniques", 200)):
        if keys == {field}:
            values = obj[field]
            if (
                not isinstance(values, list)
                or not 1 <= len(values) <= MAX_LOOKUPS
                or any(not isinstance(v, str) or not v.strip() or len(v) > maxlength for v in values)
            ):
                raise TorobRequestError("invalid lookup list")
            return Query(mode=mode, values=tuple(dict.fromkeys(values)))
    if keys == {"page", "sort"}:
        page, sort = obj["page"], obj["sort"]
        if type(page) is not int or not 1 <= page <= MAX_PAGE:
            raise TorobRequestError("invalid page")
        if not isinstance(sort, str) or sort not in SORTS:
            raise TorobRequestError("invalid sort")
        return Query(mode="page", page=page, sort=sort)
    if keys in ({"sort"}, {"sort", "cursor"}) and obj["sort"] == "product_id_desc":
        cursor = None
        if "cursor" in obj:
            cursor = _id(obj["cursor"])
            if cursor is None:
                raise TorobRequestError("invalid cursor")
        return Query(mode="cursor", cursor=cursor)
    raise TorobRequestError("exactly one documented lookup or pagination mode is required")


def public_origin(origin: str) -> str:
    """Only configured HTTPS origin, never a request-controlled URL."""
    try:
        parsed = urlsplit(origin)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.netloc != parsed.hostname
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError
        return f"https://{parsed.hostname}"
    except ValueError as exc:
        raise ValueError("invalid Torob public site origin") from exc


def lookup_url(value: str, origin: str) -> tuple[str, str | int] | None:
    """Resolve same-shop canonical slugs and legacy numeric IDs without external requests."""
    try:
        canonical = urlsplit(public_origin(origin))
        parsed = urlsplit(value)
        host = parsed.hostname
        allowed = {canonical.hostname}
        if canonical.hostname and canonical.hostname.startswith("www."):
            allowed.add(canonical.hostname[4:])
        if (
            parsed.scheme not in ("https", "http")
            or not host
            or host not in allowed
            or parsed.username is not None
            or parsed.password is not None
            or parsed.port is not None
        ):
            return None
        path = parsed.path.removesuffix("/")
        prefix = "/product/"
        if not path.startswith(prefix):
            return None
        slug = unquote(path[len(prefix):], errors="strict")
        if not slug or len(slug) > 255 or any(c in slug for c in "/\\\x00") or slug in (".", ".."):
            return None
        # The storefront treats all ASCII numeric route params as legacy IDs.
        if slug.isascii() and slug.isdigit():
            product = _id(slug.lstrip("0"))
            return ("id", product) if product is not None else None
        return "slug", slug
    except (ValueError, UnicodeError):
        return None


def integer_price(value: Decimal | None) -> int | None:
    """No rounding or Rial conversion: reject nonpositive/fractional Toman."""
    if value is None or not value.is_finite() or value <= 0 or value != value.to_integral_value():
        return None
    return int(value)
