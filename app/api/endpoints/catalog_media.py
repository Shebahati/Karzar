"""Capability-guarded image and category metadata operations."""

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_permission
from app.core.errors import ErrorCode, api_error
from app.core.permissions import Permission
from app.crud import product as crud_product
from app.db.database import get_db
from app.db.models.product import Category, ProductImage
from app.db.models.user import User
from app.schemas.catalog_media import (
    CatalogCategoryMetadata,
    CatalogCategoryPatch,
    CatalogImageAdd,
    CatalogImageOrder,
    CatalogImageRole,
    CatalogMediaImage,
    CatalogMediaImages,
)
from app.services.audit_service import record_audit
from app.services.catalog_content_service import get_content_product
from app.utils.file_storage import save_category_image_upload, save_product_image_upload
from app.utils.image_validation import ensure_image_count_within_limit, validate_product_image_url

router = APIRouter()


async def _images(db: AsyncSession, product_id: int) -> CatalogMediaImages:
    rows = await db.scalars(
        select(ProductImage)
        .where(ProductImage.product_id == product_id)
        .order_by(ProductImage.display_order, ProductImage.id)
    )
    return CatalogMediaImages(
        product_id=product_id,
        images=[
            CatalogMediaImage(
                id=row.id,
                url=row.image_url,
                is_primary=row.is_primary,
                image_role=row.image_role,
                display_order=row.display_order,
            )
            for row in rows
        ],
    )


async def _image_capacity(db: AsyncSession, product_id: int) -> int:
    count = await crud_product.count_product_images(db, product_id)
    try:
        ensure_image_count_within_limit(count)
    except ValueError as exc:
        raise api_error(400, error_code=ErrorCode.VALIDATION_FAILED, message=str(exc)) from exc
    return count


async def _finish_images(
    db: AsyncSession,
    product_id: int,
    actor: User,
    action: str,
    image_ids: list[int],
) -> CatalogMediaImages:
    await record_audit(
        db, actor_user_id=actor.id, action=action, entity_type="product",
        entity_id=product_id, details={"image_ids": image_ids},
    )
    result = await _images(db, product_id)
    await db.commit()
    return result


@router.get("/products/{product_id}/images", response_model=CatalogMediaImages)
async def read_catalog_media_images(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id)
    return await _images(db, product_id)


@router.post("/products/{product_id}/images", response_model=CatalogMediaImages, status_code=201)
async def add_catalog_media_image(
    product_id: int,
    payload: CatalogImageAdd,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id, lock=True)
    count = await _image_capacity(db, product_id)
    try:
        url = validate_product_image_url(payload.image_url)
    except ValueError as exc:
        raise api_error(400, error_code=ErrorCode.VALIDATION_FAILED, message=str(exc)) from exc
    image = await crud_product.add_product_image(
        db, product_id, url, is_primary=payload.is_primary or count == 0,
        image_role=payload.image_role,
    )
    return await _finish_images(db, product_id, actor, "catalog_image_add", [image.id])


@router.post(
    "/products/{product_id}/images/upload", response_model=CatalogMediaImages, status_code=201
)
async def upload_catalog_media_image(
    product_id: int,
    file: UploadFile = File(...),
    image_role: CatalogImageRole = Form("legacy_unknown"),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id, lock=True)
    count = await _image_capacity(db, product_id)
    try:
        url = await save_product_image_upload(product_id, file)
    except ValueError as exc:
        raise api_error(400, error_code=ErrorCode.VALIDATION_FAILED, message=str(exc)) from exc
    image = await crud_product.add_product_image(
        db, product_id, url, is_primary=count == 0, image_role=image_role,
    )
    return await _finish_images(db, product_id, actor, "catalog_image_upload", [image.id])


@router.patch("/products/{product_id}/images/reorder", response_model=CatalogMediaImages)
async def reorder_catalog_media_images(
    product_id: int,
    payload: CatalogImageOrder,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id, lock=True)
    current = await _images(db, product_id)
    if set(payload.image_ids) != {image.id for image in current.images}:
        raise api_error(
            400, error_code=ErrorCode.VALIDATION_FAILED,
            message="image_ids must include every image for this product exactly once",
        )
    await crud_product.reorder_product_images(db, product_id, payload.image_ids)
    return await _finish_images(db, product_id, actor, "catalog_image_reorder", payload.image_ids)


@router.patch("/products/{product_id}/images/{image_id}/primary", response_model=CatalogMediaImages)
async def primary_catalog_media_image(
    product_id: int,
    image_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id, lock=True)
    if not await crud_product.set_primary_product_image(db, product_id, image_id):
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Image not found for product")
    return await _finish_images(db, product_id, actor, "catalog_image_primary", [image_id])


@router.delete("/products/{product_id}/images/{image_id}", response_model=CatalogMediaImages)
async def delete_catalog_media_image(
    product_id: int,
    image_id: int,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATALOG_IMAGES_MANAGE)),
):
    await get_content_product(db, product_id, lock=True)
    if not await crud_product.delete_product_image(db, product_id, image_id):
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Image not found for product")
    remaining = await _images(db, product_id)
    if remaining.images and not any(image.is_primary for image in remaining.images):
        await crud_product.set_primary_product_image(db, product_id, remaining.images[0].id)
    return await _finish_images(db, product_id, actor, "catalog_image_delete", [image_id])


def _category_metadata(category: Category) -> CatalogCategoryMetadata:
    return CatalogCategoryMetadata(
        id=category.id, name=category.name, slug=category.slug, parent_id=category.parent_id,
        meta_title=category.meta_title, meta_description=category.meta_description,
        image_url=category.image_url,
    )


async def _locked_category(db: AsyncSession, category_id: int) -> Category:
    category = await db.scalar(select(Category).where(Category.id == category_id).with_for_update())
    if category is None:
        raise api_error(404, error_code=ErrorCode.NOT_FOUND, message="Category not found")
    return category


async def _finish_category(
    db: AsyncSession, category: Category, actor: User, fields: list[str]
) -> CatalogCategoryMetadata:
    await record_audit(
        db, actor_user_id=actor.id, action="catalog_category_metadata_update",
        entity_type="category", entity_id=category.id, details={"fields": sorted(fields)},
    )
    await db.flush()
    result = _category_metadata(category)
    await db.commit()
    return result


@router.get("/categories", response_model=list[CatalogCategoryMetadata])
async def list_catalog_category_metadata(
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATEGORY_READ)),
):
    rows = await db.scalars(select(Category).order_by(Category.id))
    return [_category_metadata(row) for row in rows]


@router.patch("/categories/{category_id}", response_model=CatalogCategoryMetadata)
async def patch_catalog_category_metadata(
    category_id: int,
    payload: CatalogCategoryPatch,
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATEGORY_METADATA_UPDATE)),
):
    category = await _locked_category(db, category_id)
    changes = payload.model_dump(exclude_unset=True)
    if "meta_title" in changes:
        category.meta_title = changes["meta_title"]
    if "meta_description" in changes:
        category.meta_description = changes["meta_description"]
    return await _finish_category(db, category, actor, list(changes))


@router.post("/categories/{category_id}/image", response_model=CatalogCategoryMetadata, status_code=201)
async def upload_catalog_category_image(
    category_id: int,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    actor: User = Depends(require_permission(Permission.CATEGORY_METADATA_UPDATE)),
):
    category = await _locked_category(db, category_id)
    try:
        category.image_url = await save_category_image_upload(category_id, file)
    except ValueError as exc:
        raise api_error(400, error_code=ErrorCode.VALIDATION_FAILED, message=str(exc)) from exc
    return await _finish_category(db, category, actor, ["image_url"])
