"""Restricted catalog content operations, deliberately disconnected from commerce."""

from math import isfinite
from typing import get_args

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ErrorCode, api_error
from app.db.models.product import Product
from app.schemas.catalog_content import (
    CatalogContentPage,
    CatalogContentPatch,
    CatalogContentProduct,
    CatalogContentStatistics,
    TechnicalKey,
)
from app.services.audit_service import record_audit
from app.utils.public_catalog import is_product_storefront_public, public_image_exists_clause
from app.utils.storefront_catalog import decimal_to_api_string

_TECHNICAL_KEYS = frozenset(get_args(TechnicalKey))
_CONTENT_FIELDS = (
    "name", "description", "short_description", "meta_title", "meta_description",
    "warranty_text", "pdf_catalog_url",
)


def project_content(product: Product, *, allow_public_price: bool) -> CatalogContentProduct:
    root = product.specifications
    technical = root.get("technical_specs") if isinstance(root, dict) else None
    safe_specs = {
        key: value
        for key, value in (technical.items() if isinstance(technical, dict) else ())
        if key in _TECHNICAL_KEYS
        and type(value) in (str, bool, int, float)
        and (not isinstance(value, float) or isfinite(value))
    }
    return CatalogContentProduct(
        id=product.id,
        sku=product.sku,
        slug=product.slug,
        name=product.name,
        category_id=product.category_id,
        brand_id=product.brand_id,
        is_active=product.is_active,
        public_price=(
            decimal_to_api_string(product.base_price)
            if allow_public_price and is_product_storefront_public(product)
            else None
        ),
        description=product.description,
        short_description=product.short_description,
        meta_title=product.meta_title,
        meta_description=product.meta_description,
        warranty_text=product.warranty_text,
        pdf_catalog_url=product.pdf_catalog_url,
        technical_specs=safe_specs,
    )


async def list_content(
    db: AsyncSession, *, skip: int, limit: int, search: str | None, allow_public_price: bool
) -> CatalogContentPage:
    filters = [Product.deleted_at.is_(None)]
    if search:
        filters.append(
            or_(
                Product.name.icontains(search, autoescape=True),
                Product.sku.icontains(search, autoescape=True),
            )
        )
    total = await db.scalar(select(func.count(Product.id)).where(*filters))
    rows = await db.scalars(
        select(Product).where(*filters).order_by(Product.id).offset(skip).limit(limit)
    )
    return CatalogContentPage(
        items=[project_content(row, allow_public_price=allow_public_price) for row in rows],
        total=total or 0,
        skip=skip,
        limit=limit,
    )


async def get_content_product(
    db: AsyncSession, product_id: int, *, lock: bool = False
) -> Product:
    stmt = select(Product).where(Product.id == product_id, Product.deleted_at.is_(None))
    if lock:
        stmt = stmt.with_for_update()
    product = await db.scalar(stmt)
    if product is None:
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Product not found")
    return product


async def patch_content(
    db: AsyncSession,
    product_id: int,
    patch: CatalogContentPatch,
    *,
    actor_user_id: int,
    allow_public_price: bool,
) -> CatalogContentProduct:
    product = await get_content_product(db, product_id, lock=True)
    changes = patch.model_dump(exclude_unset=True)
    technical_patch = changes.pop("technical_specs", None)
    if technical_patch is not None:
        root = product.specifications
        if not isinstance(root, dict) or not isinstance(root.get("technical_specs", {}), dict):
            raise api_error(
                409, error_code=ErrorCode.CONFLICT, message="Legacy technical data requires review"
            )
        existing = root.get("technical_specs", {})
        if any(isinstance(existing.get(key), dict | list) for key in technical_patch):
            raise api_error(
                409, error_code=ErrorCode.CONFLICT, message="Legacy technical data requires review"
            )
        # Replace only the JSON container so SQLAlchemy observes the write;
        # never remove or overwrite other existing sections or unknown keys.
        product.specifications = {
            **root,
            "technical_specs": {**existing, **technical_patch},
        }
    for field in _CONTENT_FIELDS:
        if field in changes:
            setattr(product, field, changes[field])
    await record_audit(
        db,
        actor_user_id=actor_user_id,
        action="catalog_content_update",
        entity_type="product",
        entity_id=product_id,
        details={
            "fields": sorted(changes),
            "technical_keys": sorted(technical_patch or {}),
        },
    )
    await db.flush()
    result = project_content(product, allow_public_price=allow_public_price)
    await db.commit()
    return result


async def catalog_content_statistics(db: AsyncSession) -> CatalogContentStatistics:
    """Count content coverage only; no commerce columns or joins."""
    stmt = select(
        func.count(Product.id),
        func.count(Product.id).filter(Product.is_active.is_(True)),
        func.count(Product.id).filter(public_image_exists_clause()),
        func.count(Product.id).filter(
            or_(Product.description.is_(None), func.length(func.trim(Product.description)) == 0)
        ),
        func.count(Product.category_id.distinct()),
        func.count(Product.brand_id.distinct()),
    ).where(Product.deleted_at.is_(None))
    total, active, with_image, without_description, categories, brands = (
        await db.execute(stmt)
    ).one()
    return CatalogContentStatistics(
        total_products=total,
        active_products=active,
        inactive_products=total - active,
        products_with_image=with_image,
        products_without_image=total - with_image,
        products_without_description=without_description,
        categories_with_products=categories,
        brands_with_products=brands,
    )
