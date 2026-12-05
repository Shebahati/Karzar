"""Product request/response Pydantic schemas for the catalog API."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import DEFAULT_TAX_PERCENT
from app.db.models.product import StockUnitEnum
from app.schemas.common import PaginatedResponse, PaginationMeta

StockUnitValue = Literal["piece", "kg", "meter", "pack"]
VALID_STOCK_UNITS = {unit.value for unit in StockUnitEnum}


class CategoryBrief(BaseModel):
    id: int
    name: str
    slug: str | None = None
    breadcrumb: list[str] = Field(default_factory=list)
    ancestor_ids: list[int] = Field(default_factory=list)
    hierarchy_label: str | None = None


class BrandBrief(BaseModel):
    id: int
    name: str
    slug: str | None = None
    country: str | None = None


ProductImageRole = Literal["legacy_unknown", "exact_model", "family_representative"]


class ProductImageResponse(BaseModel):
    id: int
    url: str
    is_primary: bool
    image_role: ProductImageRole = "legacy_unknown"

    model_config = ConfigDict(from_attributes=True)


class ProductCreate(BaseModel):
    """Validated payload for creating a new product."""

    sku: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    category_id: int = Field(
        ...,
        ge=1,
        description="Required selectable leaf category (depth 2 or 3)",
    )
    brand_id: int | None = None

    base_price: Decimal | None = Field(default=None, max_digits=15, decimal_places=2)
    is_available: bool = True
    stock_quantity: Decimal = Field(default=Decimal("0.0"), max_digits=12, decimal_places=2)
    stock_unit: StockUnitValue = "piece"

    warranty_text: str | None = None
    weight_grams: Decimal | None = None
    package_length_cm: Decimal | None = None
    package_width_cm: Decimal | None = None
    package_height_cm: Decimal | None = None
    shipping_is_fragile: bool | None = None
    shipping_is_liquid: bool | None = None
    shipping_class: Literal["parcel", "freight_only"] | None = None
    is_original: bool = True
    tax_percent: Decimal = Field(default=Decimal(str(DEFAULT_TAX_PERCENT)), ge=0, le=100)
    is_active: bool = True
    pdf_catalog_url: str | None = None
    short_description: str | None = None
    description: str | None = None
    meta_title: str | None = Field(None, max_length=255)
    meta_description: str | None = Field(None, max_length=500)
    original_price: Decimal | None = Field(default=None, max_digits=15, decimal_places=2)

    specifications: dict[str, Any] = Field(default_factory=dict)

    @field_validator(
        "base_price",
        "weight_grams",
        "stock_quantity",
    )
    @classmethod
    def check_non_negative(cls, v: Decimal | None, info) -> Decimal | None:
        if v is not None and v < Decimal("0.0"):
            raise ValueError(f"{info.field_name} cannot be negative")
        return v

    @field_validator("package_length_cm", "package_width_cm", "package_height_cm")
    @classmethod
    def check_package_dimension_positive(cls, v: Decimal | None, info) -> Decimal | None:
        if v is not None and v <= Decimal("0.0"):
            raise ValueError(f"{info.field_name} must be greater than zero when supplied")
        return v

    @field_validator("tax_percent")
    @classmethod
    def check_tax_percent(cls, v: Decimal) -> Decimal:
        if v < Decimal("0.0") or v > Decimal("100.0"):
            raise ValueError("tax_percent must be between 0 and 100")
        return v

    @field_validator("sku", mode="before")
    @classmethod
    def clean_sku(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        stripped = v.strip().upper()
        if not stripped:
            raise ValueError("sku cannot be empty or whitespace")
        return stripped

    @field_validator("name", mode="before")
    @classmethod
    def clean_name(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError("name cannot be empty or whitespace")
        return stripped

    @field_validator("stock_unit")
    @classmethod
    def validate_stock_unit(cls, v: str) -> str:
        if v not in VALID_STOCK_UNITS:
            raise ValueError(f"stock_unit must be one of: {', '.join(sorted(VALID_STOCK_UNITS))}")
        return v


class ProductUpdate(BaseModel):
    """Partial update payload; omitted fields are left unchanged.

    Explicit null on required string columns (sku, name) is rejected
    to prevent IntegrityError at the database layer. category_id may be
    omitted on PATCH (leave unchanged) but cannot be cleared to null.
    """

    sku: str | None = None
    name: str | None = None
    category_id: int | None = Field(None, ge=1)
    brand_id: int | None = None
    base_price: Decimal | None = None
    is_available: bool | None = None
    stock_quantity: Decimal | None = None
    stock_unit: StockUnitValue | None = None
    warranty_text: str | None = None
    weight_grams: Decimal | None = None
    package_length_cm: Decimal | None = None
    package_width_cm: Decimal | None = None
    package_height_cm: Decimal | None = None
    shipping_is_fragile: bool | None = None
    shipping_is_liquid: bool | None = None
    shipping_class: Literal["parcel", "freight_only"] | None = None
    is_original: bool | None = None
    tax_percent: Decimal | None = None
    is_active: bool | None = None
    pdf_catalog_url: str | None = None
    short_description: str | None = None
    description: str | None = None
    meta_title: str | None = Field(None, max_length=255)
    meta_description: str | None = Field(None, max_length=500)
    original_price: Decimal | None = None
    specifications: dict[str, Any] | None = None
    hesabfa_category_override_code: str | None = Field(None, max_length=64)

    @field_validator("sku", "name", mode="before")
    @classmethod
    def check_not_null_and_clean(cls, v: Any, info) -> Any:
        """Reject explicit null and whitespace-only values on required string fields."""
        if v is None:
            raise ValueError(f"{info.field_name} cannot be explicitly set to null")
        if not isinstance(v, str):
            return v
        stripped = v.strip()
        if not stripped:
            raise ValueError(f"{info.field_name} cannot be empty or whitespace")
        if info.field_name == "sku":
            return stripped.upper()
        return stripped

    @field_validator("stock_unit")
    @classmethod
    def validate_stock_unit(cls, v: str | None) -> str | None:
        if v is not None and v not in VALID_STOCK_UNITS:
            raise ValueError(f"stock_unit must be one of: {', '.join(sorted(VALID_STOCK_UNITS))}")
        return v

    @field_validator(
        "base_price",
        "weight_grams",
        "stock_quantity",
        "original_price",
        "tax_percent",
    )
    @classmethod
    def check_non_negative_update(cls, v: Decimal | None, info) -> Decimal | None:
        if v is not None and v < Decimal("0.0"):
            raise ValueError(f"{info.field_name} cannot be negative")
        return v

    @field_validator("package_length_cm", "package_width_cm", "package_height_cm")
    @classmethod
    def check_package_dimension_positive(cls, v: Decimal | None, info) -> Decimal | None:
        if v is not None and v <= Decimal("0.0"):
            raise ValueError(f"{info.field_name} must be greater than zero when supplied")
        return v


class ProductSummaryResponse(BaseModel):
    """PLP card shape returned by GET /products."""

    id: int
    sku: str
    slug: str | None = None
    name: str
    short_description: str | None = None
    thumbnail: str | None = None
    thumbnail_image_role: ProductImageRole = "legacy_unknown"
    base_price: str | None = None
    original_price: str | None = None
    discount_percent: int | None = None
    stock_status: str
    availability: bool = False
    is_original: bool = True
    category: CategoryBrief | None = None
    brand: BrandBrief | None = None

    model_config = ConfigDict(from_attributes=True)


class ProductDetailResponse(BaseModel):
    """Full PDP shape including images, specifications, and computed stock fields.

    Phase 2A: ``manufacturer_code`` and ``product_type_id`` are read-only
    identity fields. Presenter populates them for admin/internal audience;
    storefront responses leave them null. They are intentionally absent from
    ProductCreate/ProductUpdate — first canonical writer is deferred to Phase 2C.
    """

    id: int
    sku: str
    slug: str | None = None
    name: str
    category_id: int | None = None
    brand_id: int | None
    # Phase 2A admin/internal read — null on storefront by presenter policy.
    product_type_id: int | None = None
    manufacturer_code: str | None = Field(
        default=None,
        description=(
            "Verified canonical OEM identity when non-null. "
            "Not writable via ProductCreate/ProductUpdate (Phase 2C)."
        ),
        max_length=255,
    )
    category: CategoryBrief | None = None
    brand: BrandBrief | None = None
    base_price: str | None = None
    original_price: str | None = None
    discount_percent: int | None = None
    stock_quantity: str = "0"
    stock_unit: str
    stock_status: str
    low_stock: bool = False
    availability: bool
    is_available: bool = True
    warranty_text: str | None
    weight_grams: str | None = None
    package_length_cm: str | None = None
    package_width_cm: str | None = None
    package_height_cm: str | None = None
    shipping_is_fragile: bool | None = None
    shipping_is_liquid: bool | None = None
    shipping_class: str | None = None
    is_original: bool
    tax_percent: str
    is_active: bool
    pdf_catalog_url: str | None
    short_description: str | None = None
    description: str | None = None
    meta_title: str | None = None
    meta_description: str | None = None
    hesabfa_category_override_code: str | None = None
    thumbnail: str | None = None
    thumbnail_image_role: ProductImageRole = "legacy_unknown"
    images: list[ProductImageResponse] = Field(default_factory=list)
    specifications: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True, use_enum_values=True)


class ProductImageCreate(BaseModel):
    image_url: str = Field(..., min_length=1, max_length=500)
    is_primary: bool = False
    image_role: ProductImageRole = "legacy_unknown"


class ProductImageReorderRequest(BaseModel):
    image_ids: list[int] = Field(..., min_length=1)


class ProductImageSetPrimaryResponse(BaseModel):
    product_id: int
    image_id: int
    is_primary: bool = True


class ProductImageUploadResponse(BaseModel):
    id: int
    url: str
    is_primary: bool
    image_role: ProductImageRole = "legacy_unknown"


class ProductStatisticsResponse(BaseModel):
    total_products: int
    active_products: int
    total_stock_value: str  # always "0" — warehouse value not stored on site
    total_stock_quantity: str  # count of is_available products (legacy field name)
    available_products: int = 0
    categories: int
    brands: int


class ProductListResponse(PaginatedResponse[ProductSummaryResponse]):
    pass


class StockStatusResponse(BaseModel):
    """Admin availability snapshot (no warehouse counts on site)."""

    product_id: int
    sku: str
    is_available: bool
    availability: bool
    stock_status: str
    stock_quantity: Decimal = Decimal("0")
    low_stock: bool = False


class BulkStockAdjustItem(BaseModel):
    product_id: int = Field(..., ge=1)
    quantity_delta: Decimal
    reason: str | None = Field(None, max_length=255)


class BulkStockAdjustRequest(BaseModel):
    items: list[BulkStockAdjustItem] = Field(..., min_length=1, max_length=100)


class BulkStockAdjustResponse(BaseModel):
    updated_product_ids: list[int]


class ProductChangeLogEntry(BaseModel):
    id: int
    product_id: int
    field_name: str
    old_value: str | None = None
    new_value: str | None = None
    reason: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ProductChangeLogListResponse(BaseModel):
    data: list[ProductChangeLogEntry]
    meta: PaginationMeta


class ProductNamingPreviewProductType(BaseModel):
    id: int
    code: str
    name_fa: str
    name_en: str | None = None
    status: str


class ProductNamingPreviewBrand(BaseModel):
    id: int
    name: str
    display_governed: bool = False


class ProductNamingPreviewResponse(BaseModel):
    """Read-only Phase 2B naming preview — never mutates Product rows."""

    product_id: int
    preview_source: str = "persisted_canonical"
    current_name: str
    proposed_name: str | None = None
    state: str
    confidence: str
    naming_standard_version: str
    profile: str | None = None
    profile_resolution: str | None = None
    warnings: list[str] = Field(default_factory=list)
    reason_codes: list[str] = Field(default_factory=list)
    used_fields: list[str] = Field(default_factory=list)
    omitted_fields: list[str] = Field(default_factory=list)
    governance: dict[str, bool] = Field(default_factory=dict)
    product_type: ProductNamingPreviewProductType | None = None
    brand: ProductNamingPreviewBrand | None = None
    manufacturer_code: str | None = None
    manufacturer_code_status: str = "unset"
    mutation_check: dict[str, Any] = Field(default_factory=dict)
