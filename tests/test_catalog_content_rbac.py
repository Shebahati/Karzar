"""Restricted catalog contract and integration regression tests."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.api.deps import get_current_active_user, get_current_super_admin
from app.core import permissions
from app.db.models.user import UserRole
from app.main import app
from app.schemas.catalog_content import CatalogContentPatch
from fastapi.testclient import TestClient
from pydantic import ValidationError

client = TestClient(app)
BASE = "/api/v1/admin/catalog-content/products"


@pytest.mark.parametrize(
    "extra",
    [
        {"base_price": 1}, {"original_price": None}, {"is_available": False},
        {"stock_quantity": 2}, {"tax_percent": 0}, {"is_active": False},
        {"sku": "OTHER"}, {"category_id": 1}, {"brand_id": None},
        {"hesabfa_category_override_code": "123"}, {"specifications": {}},
        {"technical_specs": {"price": 1}},
        {"technical_specs": {"range": {"price": 1}}},
        {"technical_specs": None}, {"name": None}, {"name": "  "},
        {"pdf_catalog_url": "javascript:alert(1)"},
    ],
)
def test_patch_schema_rejects_noncontent_or_invalid_values(extra):
    with pytest.raises(ValidationError):
        CatalogContentPatch.model_validate({"description": "allowed", **extra})


def test_catalog_content_no_financial_fields_and_safe_patch(
    valid_product_data, super_admin_headers, monkeypatch
):
    valid_product_data["original_price"] = "120.00"
    valid_product_data["specifications"]["technical_specs"]["legacy_private"] = {"cost": 87}
    created = client.post("/api/v1/products/", json=valid_product_data, headers=super_admin_headers)
    assert created.status_code == 201
    product_id = created.json()["id"]
    url = f"{BASE}/{product_id}"

    assert client.get(url).status_code == 401
    original = client.get(url, headers=super_admin_headers)
    assert original.status_code == 200
    before = original.json()
    assert before["public_price"] == "99.99"
    assert before["technical_specs"] == {"range": "0-150mm"}
    assert not {
        "base_price", "original_price", "stock_quantity", "tax_percent",
        "specifications", "hesabfa_category_override_code", "is_available",
    } & before.keys()
    listing = client.get(BASE, headers=super_admin_headers)
    assert listing.status_code == 200
    assert listing.json()["items"] == [before]

    # Simulate only the later enabled role; production permissions stay dormant.
    monkeypatch.setattr(
        permissions, "_ENABLED_ROLES", permissions._ENABLED_ROLES | {"catalog_manager"}
    )
    admin_dependency = app.dependency_overrides.pop(get_current_super_admin)

    async def catalog_actor():
        return SimpleNamespace(id=1, role=UserRole.CATALOG_MANAGER, is_active=True)

    app.dependency_overrides[get_current_active_user] = catalog_actor
    push = AsyncMock(side_effect=AssertionError("Accounting push forbidden"))
    monkeypatch.setattr("app.services.hesabfa.item_push.ensure_product_in_hesabfa", push)
    try:
        assert client.get(url).status_code == 200
        assert client.get("/api/v1/products/statistics").status_code == 403
        assert client.get("/api/v1/orders").status_code == 403
        assert client.get("/api/v1/abandoned-carts").status_code == 403
        assert client.get("/api/v1/hesabfa/sales-summary").status_code == 403
        assert client.put(f"/api/v1/products/{product_id}", json={"base_price": 1}).status_code == 403
        denied = client.patch(url, json={"name": "not applied", "base_price": 1})
        assert denied.status_code == 422
        assert client.get(url).json() == before
        updated = client.patch(
            url, json={"name": "Corrected name", "technical_specs": {"range": "0-200mm"}}
        )
        assert updated.status_code == 200
        assert updated.json()["name"] == "Corrected name"
        assert updated.json()["technical_specs"] == {"range": "0-200mm"}
        assert updated.json()["public_price"] == before["public_price"]
        push.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides[get_current_super_admin] = admin_dependency

    full = client.get(f"/api/v1/products/{product_id}", headers=super_admin_headers).json()
    assert full["specifications"]["technical_specs"]["legacy_private"] == {"cost": 87}
    assert full["specifications"]["dimensions"] == {"L_mm": 236.0}
    assert full["original_price"] == "120"
    assert full["base_price"] == "99.99"


def test_inactive_product_price_is_hidden(valid_product_data, super_admin_headers):
    valid_product_data["is_active"] = False
    created = client.post("/api/v1/products/", json=valid_product_data, headers=super_admin_headers)
    assert created.status_code == 201
    response = client.get(f"{BASE}/{created.json()['id']}", headers=super_admin_headers)
    assert response.status_code == 200
    assert response.json()["public_price"] is None
