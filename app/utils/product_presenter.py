"""Map ORM Product instances to frontend-facing Pydantic response models."""

from app.core.config import settings
from app.db.models.product import Product
from app.schemas.product import (
    BrandBrief,
    CategoryBrief,
    ProductDetailResponse,
    ProductImageResponse,
    ProductSummaryResponse,
)
from app.utils.category_depth import CategoryMeta
from app.utils.public_catalog import (
    get_first_valid_public_image_url,
    is_placeholder_image_url,
)
from app.utils.specifications import normalize_specifications_for_api
from app.utils.storefront_catalog import (
    Audience,
    compute_discount_percent,
    decimal_to_api_string,
    hierarchy_separator,
    product_is_available,
    stock_status_label,
)


def stock_status_from_quantity(quantity, *, audience: Audience = "admin") -> str:
    """Deprecated: quantity ignored; treat truthy quantity as available."""
    from decimal import Decimal

    from app.utils.decimal_utils import to_decimal as _to_decimal

    qty = _to_decimal(quantity) if quantity is not None else Decimal("0")
    return stock_status_label(qty > Decimal("0.0"), audience=audience)


def absolutize_asset_url(url: str | None) -> str | None:
    if not url:
        return None
    stripped = url.strip()
    if not stripped:
        return None
    if stripped.startswith(("http://", "https://")):
        return stripped
    base = (settings.PUBLIC_ASSET_BASE or "").rstrip("/")
    if base and stripped.startswith("/"):
        return f"{base}{stripped}"
    return stripped


def get_thumbnail_url(product: Product) -> str | None:
    url = get_first_valid_public_image_url(product)
    return absolutize_asset_url(url) if url else None


def get_thumbnail_image_role(product: Product):
    """Role of the same image selected by the existing thumbnail policy."""
    url = get_first_valid_public_image_url(product)
    if url is not None:
        for image in sorted(product.images, key=lambda x: (not x.is_primary, x.display_order, x.id)):
            if (image.image_url or "").strip() == url:
                return getattr(image, "image_role", None) or "legacy_unknown"
    return "legacy_unknown"


def _category_brief(
    product: Product,
    category_metadata: dict[int, CategoryMeta] | None = None,
    *,
    audience: Audience = "storefront",
) -> CategoryBrief | None:
    if product.category is None:
        return None

    breadcrumb: list[str] = []
    ancestor_ids: list[int] = []
    if category_metadata and product.category_id in category_metadata:
        meta = category_metadata[product.category_id]
        breadcrumb = list(meta["breadcrumb"])
        ancestor_ids = list(meta["ancestor_ids"])
    else:
        breadcrumb = [product.category.name]

    separator = hierarchy_separator(audience)
    hierarchy_label = separator.join(breadcrumb) if breadcrumb else product.category.name

    return CategoryBrief(
        id=product.category.id,
        name=product.category.name,
        slug=getattr(product.category, "slug", None),
        breadcrumb=breadcrumb,
        ancestor_ids=ancestor_ids,
        hierarchy_label=hierarchy_label,
    )


def _brand_brief(product: Product) -> BrandBrief | None:
    if product.brand is None:
        return None
    return BrandBrief(
        id=product.brand.id,
        name=product.brand.name,
        slug=getattr(product.brand, "slug", None),
        country=product.brand.country,
    )


def _images(product: Product, *, audience: Audience = "storefront") -> list[ProductImageResponse]:
    rows = sorted(
        product.images,
        key=lambda img: (not img.is_primary, img.display_order, img.id),
    )
    if audience == "storefront":
        rows = [
            image
            for image in rows
            if (image.image_url or "").strip() and not is_placeholder_image_url(image.image_url)
        ]
    return [
        ProductImageResponse(
            id=image.id,
            url=absolutize_asset_url(image.image_url) or image.image_url,
            is_primary=image.is_primary,
            image_role=getattr(image, "image_role", None) or "legacy_unknown",
        )
        for image in rows
    ]


def to_product_summary(
    product: Product,
    category_metadata: dict[int, CategoryMeta] | None = None,
    *,
    audience: Audience = "storefront",
) -> ProductSummaryResponse:
    available = product_is_available(product)
    return ProductSummaryResponse(
        id=product.id,
        sku=product.sku,
        slug=product.slug,
        name=product.name,
        short_description=product.short_description,
        thumbnail=get_thumbnail_url(product),
        thumbnail_image_role=get_thumbnail_image_role(product),
        base_price=decimal_to_api_string(product.base_price),
        original_price=decimal_to_api_string(product.original_price),
        discount_percent=compute_discount_percent(product.base_price, product.original_price),
        stock_status=stock_status_label(available, audience=audience),
        availability=available,
        is_original=product.is_original,
        category=_category_brief(product, category_metadata, audience=audience),
        brand=_brand_brief(product),
    )


def to_product_detail(
    product: Product,
    category_metadata: dict[int, CategoryMeta] | None = None,
    *,
    audience: Audience = "storefront",
) -> ProductDetailResponse:
    available = product_is_available(product)
    # Phase 2A: expose OEM / Product Type identity to admin/internal only.
    # Storefront keeps null until a deliberate public exposure decision.
    admin_identity = audience == "admin"
    return ProductDetailResponse(
        id=product.id,
        sku=product.sku,
        slug=product.slug,
        name=product.name,
        category_id=product.category_id,
        brand_id=product.brand_id,
        product_type_id=(
            getattr(product, "product_type_id", None) if admin_identity else None
        ),
        manufacturer_code=(
            getattr(product, "manufacturer_code", None) if admin_identity else None
        ),
        category=_category_brief(product, category_metadata, audience=audience),
        brand=_brand_brief(product),
        base_price=decimal_to_api_string(product.base_price),
        original_price=decimal_to_api_string(product.original_price),
        discount_percent=compute_discount_percent(product.base_price, product.original_price),
        stock_quantity="0",
        stock_unit=product.stock_unit.value
        if hasattr(product.stock_unit, "value")
        else str(product.stock_unit),
        stock_status=stock_status_label(available, audience=audience),
        low_stock=False,
        availability=available,
        is_available=bool(getattr(product, "is_available", True)),
        warranty_text=product.warranty_text,
        weight_grams=decimal_to_api_string(product.weight_grams),
        package_length_cm=decimal_to_api_string(product.package_length_cm),
        package_width_cm=decimal_to_api_string(product.package_width_cm),
        package_height_cm=decimal_to_api_string(product.package_height_cm),
        shipping_is_fragile=getattr(product, "shipping_is_fragile", None),
        shipping_is_liquid=getattr(product, "shipping_is_liquid", None),
        shipping_class=getattr(product, "shipping_class", None),
        is_original=product.is_original,
        tax_percent=decimal_to_api_string(product.tax_percent) or "0",
        is_active=product.is_active,
        pdf_catalog_url=product.pdf_catalog_url,
        short_description=product.short_description,
        description=product.description,
        meta_title=product.meta_title,
        meta_description=product.meta_description,
        hesabfa_category_override_code=(
            getattr(product, "hesabfa_category_override_code", None)
            if admin_identity
            else None
        ),
        thumbnail=get_thumbnail_url(product),
        thumbnail_image_role=get_thumbnail_image_role(product),
        images=_images(product, audience=audience),
        specifications=normalize_specifications_for_api(
            dict(product.specifications or {}),
            audience=audience,
        ),
        created_at=product.created_at,
        updated_at=product.updated_at,
    )
