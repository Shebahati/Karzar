"""Regression: checkout must not 422 on stale acquisition cookies or API skew."""

from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.schemas.storefront import CheckoutRequest


def _purchase_base() -> dict:
    return {
        "mode": "purchase",
        "customer": {"full_name": "خریدار", "phone": "09125550202", "is_guest": False},
        "items": [{"product_id": 1, "quantity": 1}],
        "shipping": {
            "province": "تهران",
            "city": "تهران",
            "postal_code": "1234567890",
            "address_line": "خیابان تست پلاک ۱۰ واحد ۱",
        },
        "shipping_method_code": "tipax_standard",
    }


def test_checkout_request_coerces_invalid_acquisition_to_none():
    payload = CheckoutRequest.model_validate(
        {
            **_purchase_base(),
            "acquisition": {
                "first_touch": {
                    "source": "facebook",
                    "method": "utm",
                    "captured_at": datetime.now(UTC).isoformat(),
                },
                "last_non_direct_touch": None,
            },
        }
    )
    assert payload.acquisition is None


def test_legacy_api_extra_forbid_rejects_acquisition_field():
    """Simulates production API build before order attribution (PR #555)."""

    class LegacyCheckoutRequest(BaseModel):
        model_config = ConfigDict(extra="forbid")
        mode: str
        customer: dict
        items: list[dict] = Field(..., min_length=1)
        note: str | None = None
        shipping: dict | None = None
        company_name: str | None = None
        shipping_quote_token: str | None = None
        shipping_method_code: str | None = None

    body = {
        "mode": "purchase",
        "customer": {"full_name": "خریدار", "phone": "09125550202", "is_guest": False},
        "items": [{"product_id": 1, "quantity": 1}],
        "shipping": {
            "province": "تهران",
            "city": "تهران",
            "postal_code": "1234567890",
            "address_line": "خیابان تست پلاک ۱۰ واحد ۱",
        },
        "shipping_method_code": "tipax_standard",
        "acquisition": None,
    }

    try:
        LegacyCheckoutRequest.model_validate(body)
        raise AssertionError("expected validation failure")
    except ValidationError as exc:
        locs = {tuple(err["loc"]) for err in exc.errors() if err["type"] == "extra_forbidden"}
        assert ("acquisition",) in locs
