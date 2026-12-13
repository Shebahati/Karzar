"""Explicit contracts for nonfinancial image and category management."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CatalogImageRole = Literal["legacy_unknown", "exact_model", "family_representative"]


class CatalogImageAdd(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    image_url: str = Field(min_length=1, max_length=500)
    is_primary: bool = False
    image_role: CatalogImageRole = "legacy_unknown"


class CatalogImageOrder(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    image_ids: list[int] = Field(min_length=1)

    @model_validator(mode="after")
    def unique_ids(self):
        if any(image_id <= 0 for image_id in self.image_ids):
            raise ValueError("Image IDs must be positive")
        if len(set(self.image_ids)) != len(self.image_ids):
            raise ValueError("Image IDs must be unique")
        return self


class CatalogMediaImage(BaseModel):
    id: int
    url: str
    is_primary: bool
    image_role: CatalogImageRole
    display_order: int


class CatalogMediaImages(BaseModel):
    product_id: int
    images: list[CatalogMediaImage]


class CatalogCategoryMetadata(BaseModel):
    id: int
    name: str
    slug: str
    parent_id: int | None
    meta_title: str | None
    meta_description: str | None
    image_url: str | None


class CatalogCategoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    meta_title: str | None = Field(default=None, max_length=255)
    meta_description: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def nonempty_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one metadata field is required")
        return self
