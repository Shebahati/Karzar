"""Capability-guarded endpoints for the restricted product content editor."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.permissions import Permission, has_permission
from app.db.database import get_db
from app.db.models.user import User
from app.schemas.catalog_content import (
    CatalogContentPage,
    CatalogContentPatch,
    CatalogContentProduct,
    CatalogContentStatistics,
)
from app.services.catalog_content_service import (
    catalog_content_statistics,
    get_content_product,
    list_content,
    patch_content,
    project_content,
)

router = APIRouter()


@router.get("/products", response_model=CatalogContentPage)
async def list_catalog_content_products(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    search: str | None = Query(None, max_length=255),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_READ)),
):
    return await list_content(
        db, skip=skip, limit=limit, search=search,
        allow_public_price=has_permission(actor.role, Permission.CATALOG_PUBLIC_PRICE_READ),
    )


@router.get("/products/{product_id}", response_model=CatalogContentProduct)
async def read_catalog_content_product(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_READ)),
):
    product = await get_content_product(db, product_id)
    return project_content(
        product,
        allow_public_price=has_permission(actor.role, Permission.CATALOG_PUBLIC_PRICE_READ),
    )


@router.patch("/products/{product_id}", response_model=CatalogContentProduct)
async def update_catalog_content_product(
    product_id: int,
    patch: CatalogContentPatch,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_CONTENT_UPDATE)),
):
    return await patch_content(
        db, product_id, patch, actor_user_id=actor.id,
        allow_public_price=has_permission(actor.role, Permission.CATALOG_PUBLIC_PRICE_READ),
    )


@router.get("/statistics", response_model=CatalogContentStatistics)
async def read_catalog_content_statistics(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_STATS_READ)),
):
    return await catalog_content_statistics(db)
