"""Nonfinancial catalog DTOs. Never reuse the administrative ProductUpdate."""

from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    model_validator,
)

TechnicalKey = Literal[
    "range", "accuracy", "resolution", "material", "standard", "battery_type",
    "grade", "coating", "geometry", "insert_shape", "corner_radius_mm",
    "diameter_mm", "flutes", "helix_angle", "length_of_cut_mm", "point_angle",
    "flute_length_mm",
]
TechnicalValue = str | StrictBool | StrictInt | Annotated[StrictFloat, Field(allow_inf_nan=False)]


class CatalogContentPatch(BaseModel):
    """Patch content only; a supplied unknown key invalidates the entire request."""

    model_config = ConfigDict(extra="forbid", strict=True)

    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=50000)
    short_description: str | None = Field(default=None, max_length=5000)
    meta_title: str | None = Field(default=None, max_length=255)
    meta_description: str | None = Field(default=None, max_length=500)
    warranty_text: str | None = Field(default=None, max_length=255)
    pdf_catalog_url: str | None = Field(default=None, max_length=500)
    technical_specs: dict[TechnicalKey, TechnicalValue] | None = None

    @model_validator(mode="after")
    def validate_changes(self):
        if not self.model_fields_set:
            raise ValueError("At least one content field is required")
        if "name" in self.model_fields_set:
            if self.name is None or not self.name.strip():
                raise ValueError("name cannot be null or blank")
            self.name = self.name.strip()
        if "technical_specs" in self.model_fields_set:
            if not self.technical_specs:
                raise ValueError("technical_specs must contain at least one approved key")
            if any(isinstance(v, str) and len(v) > 2000 for v in self.technical_specs.values()):
                raise ValueError("Technical text cannot exceed 2000 characters")
        if self.pdf_catalog_url is not None and not self.pdf_catalog_url.startswith(
            ("https://", "http://", "/static/")
        ):
            raise ValueError("Catalog URL must be HTTP(S) or a local static path")
        return self


class CatalogContentProduct(BaseModel):
    """Explicit projection; no finance, stock, accounting or arbitrary JSON."""

    id: int
    sku: str
    slug: str
    name: str
    category_id: int
    brand_id: int | None
    is_active: bool
    public_price: str | None
    description: str | None
    short_description: str | None
    meta_title: str | None
    meta_description: str | None
    warranty_text: str | None
    pdf_catalog_url: str | None
    technical_specs: dict[TechnicalKey, TechnicalValue]


class CatalogContentPage(BaseModel):
    items: list[CatalogContentProduct]
    total: int
    skip: int
    limit: int


class CatalogContentStatistics(BaseModel):
    """Nonfinancial catalog coverage across non-deleted products."""

    total_products: int
    active_products: int
    inactive_products: int
    products_with_image: int
    products_without_image: int
    products_without_description: int
    categories_with_products: int
    brands_with_products: int
