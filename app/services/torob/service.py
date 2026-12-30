"""Read-only Torob catalog query with exact eligible-set pagination."""

from __future__ import annotations

import math

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only, selectinload

from app.core.config import settings
from app.db.models.product import Category, Product, ProductImage
from app.db.models.torob import TorobProductChange
from app.schemas.torob import TorobProductsResponse
from app.services.torob.contract import PAGE_SIZE, Query, lookup_url, product_id_for_page_unique
from app.services.torob.presenter import image_url, page_url, present_product, valid_dates
from app.utils.public_catalog import storefront_public_product_filters


class TorobCatalogDrift(RuntimeError):
    """A selected product became ineligible during the read; retry the request."""


def _lookup_filters(query: Query):
    if query.mode == "uniques":
        ids = [value for raw in query.values if (value := product_id_for_page_unique(raw)) is not None]
        return Product.id.in_(ids)
    if query.mode == "urls":
        keys = [
            result
            for raw in query.values
            if (result := lookup_url(raw, settings.TOROB_PUBLIC_SITE_ORIGIN)) is not None
        ]
        url_ids = [value for kind, value in keys if kind == "id" and isinstance(value, int)]
        slugs = [value for kind, value in keys if kind == "slug" and isinstance(value, str)]
        return or_(Product.id.in_(url_ids), Product.slug.in_(slugs))
    if query.mode == "cursor" and query.cursor is not None:
        return Product.id < query.cursor
    return None


def public_product_options():
    """Only fields actually needed by the adapter; no internal/admin payload."""
    return (
        load_only(
            Product.id, Product.slug, Product.sku, Product.name, Product.category_id,
            Product.base_price, Product.original_price, Product.is_available, Product.is_active,
            Product.deleted_at, Product.warranty_text, Product.short_description,
            Product.specifications, Product.created_at, Product.updated_at,
        ),
        selectinload(Product.images).load_only(
            ProductImage.id, ProductImage.product_id, ProductImage.image_url, ProductImage.image_role,
            ProductImage.is_primary, ProductImage.display_order,
        ),
        selectinload(Product.category).load_only(Category.id, Category.name),
    )


async def _eligible_ids(db: AsyncSession, query: Query) -> list[int]:
    """Resolve the final eligible set before page slicing.

    Only narrow product/image columns are scanned; product JSONB/description and
    relationships are loaded for selected IDs only. One joined query, no N+1.
    """
    effective_update = func.greatest(Product.updated_at, TorobProductChange.changed_at)
    stmt = (
        select(
            Product.id, Product.slug, Product.name, Product.created_at, effective_update,
            ProductImage.image_url, ProductImage.image_role,
        )
        .join(ProductImage, ProductImage.product_id == Product.id)
        .outerjoin(TorobProductChange, TorobProductChange.product_id == Product.id)
        .where(*storefront_public_product_filters())
    )
    condition = _lookup_filters(query)
    if condition is not None:
        stmt = stmt.where(condition)
    if query.sort == "date_added_desc":
        stmt = stmt.order_by(Product.created_at.desc(), Product.id.desc(), ProductImage.id.asc())
    elif query.sort == "date_updated_desc":
        stmt = stmt.order_by(effective_update.desc(), Product.id.desc(), ProductImage.id.asc())
    else:
        stmt = stmt.order_by(Product.id.desc(), ProductImage.id.asc())
    found: dict[int, None] = {}
    for pid, slug, name, created, updated, raw_image, role in (await db.execute(stmt)).all():
        if pid in found:
            continue
        if not (name or "").strip() or page_url(slug, pid) is None or not valid_dates(created, updated):
            continue
        if image_url(raw_image, role) is not None:
            found[pid] = None
    return list(found)


async def list_products(db: AsyncSession, query: Query) -> TorobProductsResponse:
    # get_db provides a fresh session. Consistent snapshot for eligibility,
    # ordering, dates and related rows; no DB writes in this API transaction.
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
    ids = await _eligible_ids(db, query)
    total: int | None = len(ids)
    next_cursor: str | None = None
    current_page: int | None = 1
    max_pages: int | None = max(1, math.ceil(len(ids) / PAGE_SIZE))
    if query.mode == "cursor":
        selected = ids[:PAGE_SIZE]
        next_cursor = str(selected[-1]) if len(ids) > PAGE_SIZE else None
        total = max_pages = current_page = None
    elif query.mode == "page":
        assert query.page is not None
        offset = (query.page - 1) * PAGE_SIZE
        selected = ids[offset : offset + PAGE_SIZE]
        current_page = query.page
    else:
        selected = ids
        max_pages = 1
    rows = []
    if selected:
        stmt = (
            select(Product, TorobProductChange.changed_at)
            .outerjoin(TorobProductChange, TorobProductChange.product_id == Product.id)
            .where(Product.id.in_(selected), *storefront_public_product_filters())
            .options(*public_product_options())
        )
        by_id = {p.id: (p, changed) for p, changed in (await db.execute(stmt)).all()}
        for pid in selected:
            pair = by_id.get(pid)
            row = present_product(pair[0], source_updated_at=pair[1]) if pair is not None else None
            if row is None:
                raise TorobCatalogDrift("catalog changed during read")
            rows.append(row)
    return TorobProductsResponse(
        current_page=current_page, total=total, max_pages=max_pages,
        next_cursor=next_cursor, products=rows,
    )
