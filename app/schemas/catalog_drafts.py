"""Nonfinancial, draft-only CMS and knowledge contracts."""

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


class _StrictPayload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class CatalogArticleTextBlock(_StrictPayload):
    type: Literal["paragraph", "heading"]
    text: str = Field(min_length=1, max_length=20000)


class CatalogArticleListBlock(_StrictPayload):
    type: Literal["list"]
    items: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(
        min_length=1, max_length=100
    )


ArticleBlock = Annotated[
    CatalogArticleTextBlock | CatalogArticleListBlock, Field(discriminator="type")
]


class CatalogArticleCreate(_StrictPayload):
    slug: str = Field(min_length=1, max_length=200, pattern=r"^[\w]+(?:-[\w]+)*$")
    title: str = Field(min_length=1, max_length=255)
    excerpt: str = Field(min_length=1, max_length=10000)
    reading_minutes: int = Field(default=5, ge=1, le=180)
    blocks: list[ArticleBlock] = Field(default_factory=list, max_length=200)


class CatalogArticlePatch(_StrictPayload):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    excerpt: str | None = Field(default=None, min_length=1, max_length=10000)
    reading_minutes: int | None = Field(default=None, ge=1, le=180)
    blocks: list[ArticleBlock] | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def nonempty_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one draft content field is required")
        if any(getattr(self, field) is None for field in self.model_fields_set):
            raise ValueError("Draft fields cannot be set to null")
        return self


class CatalogArticleDraft(BaseModel):
    id: int
    slug: str
    title: str
    excerpt: str
    reading_minutes: int
    is_published: Literal[False] = False
    blocks: list[ArticleBlock] | None
    blocks_editable: bool


class CatalogArticlePage(BaseModel):
    items: list[CatalogArticleDraft]
    total: int
    skip: int
    limit: int


class CatalogFactRange(_StrictPayload):
    min: float
    max: float


class CatalogFactQuantity(_StrictPayload):
    magnitude: float
    qualifier: str | None = Field(default=None, max_length=64)


FactValue = (
    str | StrictBool | StrictInt | StrictFloat | list[str] | CatalogFactRange | CatalogFactQuantity
)


class CatalogFactCreate(_StrictPayload):
    definition_id: str = Field(min_length=1, max_length=64)
    value: FactValue
    unit: str | None = Field(default=None, max_length=32)
    qualifier: str | None = Field(default=None, max_length=64)
    source_id: str = Field(min_length=1, max_length=255)
    confidence: float | None = Field(default=None, ge=0, le=1)


class CatalogFactPatch(_StrictPayload):
    value: FactValue | None = None
    unit: str | None = Field(default=None, max_length=32)
    qualifier: str | None = Field(default=None, max_length=64)
    source_id: str | None = Field(default=None, min_length=1, max_length=255)
    confidence: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="after")
    def nonempty_patch(self):
        if not self.model_fields_set:
            raise ValueError("At least one Fact field is required")
        if "value" in self.model_fields_set and self.value is None:
            raise ValueError("Fact value cannot be null")
        if "source_id" in self.model_fields_set and self.source_id is None:
            raise ValueError("source_id cannot be null")
        return self


class CatalogTechnicalProperty(BaseModel):
    definition_id: str
    key: str
    label_fa: str
    label_en: str
    data_type: str
    default_unit: str | None


class CatalogAssertedFact(BaseModel):
    id: int
    product_id: int
    definition_id: str
    value: FactValue
    unit: str | None
    qualifier: str | None
    confidence: float | None
    status: Literal["asserted"] = "asserted"
