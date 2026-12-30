"""Map public Karzar catalog attributes to Torob (no catalog writes)."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import quote, urlsplit

from app.core.config import settings
from app.db.models.product import Product
from app.schemas.torob import TorobProduct
from app.services.torob.contract import integer_price, page_unique_for_product, public_origin
from app.utils.product_presenter import absolutize_asset_url
from app.utils.public_catalog import (
    is_placeholder_image_url,
    is_product_storefront_public,
    product_image_materialized_on_disk,
)
from app.utils.specifications import normalize_specifications_for_api


def image_url(raw: str | None, role: str | None) -> str | None:
    if role == "family_representative" or is_placeholder_image_url(raw):
        return None
    absolute = absolutize_asset_url(raw)
    if not absolute or len(absolute) > 1000:
        return None
    try:
        parsed = urlsplit(absolute)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
        ):
            return None
    except ValueError:
        return None
    if settings.STOREFRONT_REQUIRE_MATERIALIZED_IMAGES and not product_image_materialized_on_disk(raw):
        return None
    return absolute


def page_url(slug: str, product_id: int) -> str | None:
    if not 1 <= product_id <= 2_147_483_647 or not slug or len(slug) > 255 or not slug.strip() or any(c in slug for c in "/\\\x00") or slug in (".", ".."):
        return None
    if slug.isascii() and slug.isdigit() and slug != str(product_id):
        return None
    url = f"{public_origin(settings.TOROB_PUBLIC_SITE_ORIGIN)}/product/{quote(slug, safe='')}"
    return url if len(url) <= 1500 else None


def valid_dates(created: datetime | None, updated: datetime | None) -> bool:
    return all(isinstance(d, datetime) and d.utcoffset() is not None for d in (created, updated))


def public_specs(product: Product) -> dict[str, str | int]:
    normalized = normalize_specifications_for_api(product.specifications, audience="storefront")
    # Explicit public section allowlist; never export arbitrary root JSONB keys.
    result: dict[str, str | int] = {}
    for section in ("technical_specs", "dimensions"):
        for row in normalized.get(section, []):
            key, value = str(row.get("key", "")).strip(), str(row.get("value", "")).strip()
            if key and value:
                result.setdefault(key, value)
    for key, value in normalized.get("features", {}).items():
        if isinstance(value, str | int | float | bool):
            result.setdefault(str(key), str(value))
    if product.sku:
        result.setdefault("شناسه کالا", product.sku)
    return result


def present_product(product: Product, *, source_updated_at: datetime | None = None) -> TorobProduct | None:
    if not is_product_storefront_public(product) or not (product.name or "").strip():
        return None
    url = page_url(product.slug, product.id)
    if url is None or not valid_dates(product.created_at, product.updated_at):
        return None
    images = []
    for row in sorted(product.images or [], key=lambda i: (not i.is_primary, i.display_order, i.id)):
        link = image_url(row.image_url, row.image_role)
        if link and link not in images:
            images.append(link)
    if not images:
        return None
    base = integer_price(product.base_price)
    available = bool(product.is_available and base is not None)
    old = integer_price(product.original_price)
    return TorobProduct(
        page_unique=page_unique_for_product(product.id),
        page_url=url,
        title=product.name.strip()[:500],
        current_price=base if available else 0,
        old_price=old if available and old is not None and base is not None and old > base else None,
        availability=available,
        category_name=(product.category.name[:200] if product.category and product.category.name else None),
        image_links=images,
        spec=public_specs(product),
        guarantee=(product.warranty_text or "").strip()[:200] or None,
        short_desc=(product.short_description or "").strip()[:500] or None,
        date_added=product.created_at,
        date_updated=max(product.updated_at, source_updated_at) if source_updated_at is not None else product.updated_at,
    )
