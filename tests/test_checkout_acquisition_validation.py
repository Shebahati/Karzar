"""Regression: checkout must not 422 on stale acquisition cookies or API skew."""

import json
from datetime import UTC, datetime
from typing import Literal

from app.schemas.storefront import (
    CheckoutCustomer,
    CheckoutLineInput,
    CheckoutRequest,
    ShippingAddress,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class LegacyCheckoutRequest(BaseModel):
    """Production API contract before order attribution (commit 3d21491)."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["purchase", "inquiry"]
    customer: CheckoutCustomer
    items: list[CheckoutLineInput] = Field(..., min_length=1)
    note: str | None = Field(None, max_length=500)
    shipping: ShippingAddress | None = None
    company_name: str | None = Field(None, max_length=120)
    shipping_quote_token: str | None = Field(None, max_length=128)
    shipping_method_code: str | None = Field(None, max_length=64)


def _hotfix_storefront_checkout_body() -> dict:
    """Serialized POST /checkout body after PR #574 (flag off — no acquisition key)."""
    return {
        "mode": "purchase",
        "customer": {"full_name": "خریدار", "phone": "09125550202", "is_guest": False},
        "items": [{"product_id": 1, "quantity": 1}],
        "note": None,
        "shipping": {
            "province": "تهران",
            "city": "تهران",
            "postal_code": "1234567890",
            "address_line": "خیابان تست پلاک ۱۰ واحد ۱",
            "location_code": None,
        },
        "shipping_quote_token": None,
        "shipping_method_code": "tipax_standard",
        "company_name": None,
    }


def test_checkout_request_coerces_invalid_acquisition_to_none():
    body = _hotfix_storefront_checkout_body()
    body["acquisition"] = {
        "first_touch": {
            "source": "facebook",
            "method": "utm",
            "captured_at": datetime.now(UTC).isoformat(),
        },
        "last_non_direct_touch": None,
    }
    payload = CheckoutRequest.model_validate(body)
    assert payload.acquisition is None


def test_hotfix_payload_has_no_acquisition_and_passes_legacy_contract():
    body = _hotfix_storefront_checkout_body()
    serialized = json.loads(json.dumps(body))
    assert "acquisition" not in serialized
    LegacyCheckoutRequest.model_validate(serialized)


def test_legacy_api_extra_forbid_rejects_acquisition_field():
    body = _hotfix_storefront_checkout_body()
    body["acquisition"] = None

    try:
        LegacyCheckoutRequest.model_validate(body)
        raise AssertionError("expected validation failure")
    except ValidationError as exc:
        locs = {tuple(err["loc"]) for err in exc.errors() if err["type"] == "extra_forbidden"}
        assert ("acquisition",) in locs
