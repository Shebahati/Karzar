"""Storefront content and commerce response schemas."""

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from app.schemas.auth import PHONE_PATTERN
from app.services.order_attribution import AcquisitionCheckoutSnapshot

BlogBlock = (
    dict[Literal["type"], Literal["paragraph"]]
    | dict[Literal["type"], Literal["heading"]]
    | dict[Literal["type"], Literal["list"]]
)


class ArticleTeaser(BaseModel):
    id: int
    slug: str
    title: str
    excerpt: str
    cover_image: str
    published_at: datetime
    reading_minutes: int

    model_config = ConfigDict(from_attributes=True)


class BlogPostResponse(ArticleTeaser):
    author: str
    tags: list[str] = Field(default_factory=list)
    related_product_ids: list[int] = Field(default_factory=list)
    blocks: list[dict[str, Any]] = Field(default_factory=list)


class ArticleListResponse(BaseModel):
    data: list[ArticleTeaser]


class HeroSlideResponse(BaseModel):
    id: int
    title: str
    subtitle: str = ""
    cta_label: str = ""
    cta_href: str = ""
    image: str
    accent: str

    model_config = ConfigDict(from_attributes=True)


class HeroSlideListResponse(BaseModel):
    data: list[HeroSlideResponse]


class NavGroupPublicResponse(BaseModel):
    """Public megamenu group config consumed by the storefront."""

    id: int
    slug: str
    label: str
    sort_order: int
    highlight: bool = False
    root_category_ids: list[int] = Field(default_factory=list)

    model_config = ConfigDict(from_attributes=True)


class NavGroupPublicListResponse(BaseModel):
    data: list[NavGroupPublicResponse]
    # Additive public contract: distinguish unconfigured from all-disabled.
    configured: bool = False
    # Roots assigned to intentionally disabled groups must not resurface as
    # automatically generated singleton buyer groups.
    disabled_root_category_ids: list[int] = Field(default_factory=list)


class ProductCommentResponse(BaseModel):
    id: int
    product_id: int
    author_name: str
    rating: int
    body: str
    created_at: datetime
    is_verified_buyer: bool

    model_config = ConfigDict(from_attributes=True)


class ProductCommentListResponse(BaseModel):
    data: list[ProductCommentResponse]


class ProductCommentCreateRequest(BaseModel):
    author_name: str = Field(..., min_length=2, max_length=100)
    rating: int = Field(..., ge=1, le=5)
    body: str = Field(..., min_length=3)


class RelatedProductsResponse(BaseModel):
    data: list[Any]


class ContactRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    phone: str
    subject: str = Field(..., min_length=3, max_length=200)
    message: str = Field(..., min_length=10)

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        normalized = value.strip()
        if not PHONE_PATTERN.match(normalized):
            raise ValueError("Phone number must be a valid Iranian mobile number (09XXXXXXXXX)")
        return normalized


class ContactResponse(BaseModel):
    ok: bool = True
    ticket: str


class CheckoutLineInput(BaseModel):
    product_id: int
    quantity: int = Field(..., ge=1)


class CheckoutCustomer(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=100)
    phone: str
    is_guest: bool = True

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        normalized = value.strip()
        if not PHONE_PATTERN.match(normalized):
            raise ValueError("Phone number must be a valid Iranian mobile number (09XXXXXXXXX)")
        return normalized


class ShippingAddress(BaseModel):
    province: str = Field(..., min_length=2)
    city: str = Field(..., min_length=2)
    postal_code: str | None = None
    address_line: str = Field(..., min_length=10)
    # Legacy Postex city code — optional for Tipax/Chapar/Tehran Express checkout.
    location_code: int | None = Field(None, ge=1)

    @field_validator("postal_code", mode="before")
    @classmethod
    def validate_postal_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = str(value).strip()
        if not normalized:
            return None
        if re.fullmatch(r"[0-9]{10}", normalized) is None:
            raise ValueError("postal_code must be exactly 10 ASCII digits")
        return normalized


class PurchaseCheckoutStatusResponse(BaseModel):
    """Public read of the purchase kill switch. Inquiry checkout is unaffected."""

    purchase_checkout_enabled: bool
    message: str | None = None


class CheckoutRequest(BaseModel):
    """Customer checkout payload. Shipping payment mode is server-owned — never client-set."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["purchase", "inquiry"]
    customer: CheckoutCustomer
    items: list[CheckoutLineInput] = Field(..., min_length=1)
    note: str | None = Field(None, max_length=500)
    shipping: ShippingAddress | None = None
    company_name: str | None = Field(None, max_length=120)
    shipping_quote_token: str | None = Field(None, max_length=128)
    # Server resolves provider/service/payment from this code only.
    shipping_method_code: str | None = Field(None, max_length=64)
    acquisition: AcquisitionCheckoutSnapshot | None = None

    @field_validator("acquisition", mode="before")
    @classmethod
    def _coerce_acquisition(cls, value: object) -> object | None:
        if value is None:
            return None
        try:
            return AcquisitionCheckoutSnapshot.model_validate(value)
        except ValidationError:
            return None


class CheckoutResponse(BaseModel):
    order_id: int
    tracking_code: str
    mode: Literal["purchase", "inquiry"]
    status: str
    status_label: str
    estimated_total: str | None = None
    created_at: datetime
    payment_url: str | None = None
    authority: str | None = None
    shipping_payment_mode: str | None = None
    # Explicit presentation hint: prepaid | receiver_due | none (never "free" from amount=0)
    shipping_display: Literal["prepaid", "receiver_due", "none"] | None = None