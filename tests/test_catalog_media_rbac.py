"""RBAC image and category isolation regression tests."""

from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.api.deps import (
    get_current_active_user,
    get_current_super_admin,
    get_optional_current_user,
)
from app.core import permissions
from app.db.models.user import UserRole
from app.main import app
from app.schemas.catalog_media import CatalogCategoryPatch, CatalogImageAdd, CatalogImageOrder
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

client = TestClient(app)
BASE = "/api/v1/admin/catalog-content"


@pytest.mark.parametrize(
    "model,payload",
    [
        (CatalogCategoryPatch, {"meta_title": "title", "hesabfa_category_code": "1"}),
        (CatalogCategoryPatch, {"meta_title": "title", "slug": "different"}),
        (CatalogCategoryPatch, {"parent_id": None}),
        (CatalogCategoryPatch, {"name": "new"}),
        (CatalogCategoryPatch, {"megamenu_hidden": True}),
        (CatalogCategoryPatch, {}),
        (CatalogImageAdd, {"image_url": "https://example.com/a.jpg", "base_price": 1}),
        (CatalogImageOrder, {"image_ids": [1, 1]}),
        (CatalogImageOrder, {"image_ids": [0]}),
    ],
)
def test_media_payload_denials(model, payload):
    with pytest.raises(ValidationError):
        model.model_validate(payload)


def _png():
    buffer = BytesIO()
    Image.new("RGB", (4, 4), "red").save(buffer, format="PNG")
    return buffer.getvalue()


def _without_accounting(nodes):
    return all(
        node["hesabfa_category_code"] is None
        and _without_accounting(node.get("subcategories", []))
        for node in nodes
    )


def test_restricted_media_and_categories(
    valid_product_data, super_admin_headers, monkeypatch, tmp_path
):
    account = client.put(
        "/api/v1/categories/3",
        json={"hesabfa_category_code": "private-code"},
        headers=super_admin_headers,
    )
    assert account.status_code == 200
    assert account.json()["hesabfa_category_code"] == "private-code"
    assert client.get("/api/v1/categories/slug/0-150mm-range").json()["hesabfa_category_code"] is None
    assert (
        client.get("/api/v1/categories/slug/0-150mm-range", headers=super_admin_headers)
        .json()["hesabfa_category_code"] == "private-code"
    )
    assert _without_accounting(client.get("/api/v1/categories/tree").json())
    assert _without_accounting(client.get("/api/v1/categories/").json()["data"])

    created = client.post("/api/v1/products/", json=valid_product_data, headers=super_admin_headers)
    assert created.status_code == 201
    product_id = created.json()["id"]
    created_other = client.post(
        "/api/v1/products/", json={**valid_product_data, "sku": "OTHER-002"},
        headers=super_admin_headers,
    )
    assert created_other.status_code == 201
    other_id = created_other.json()["id"]
    image_url = f"{BASE}/products/{product_id}/images"
    other_url = f"{BASE}/products/{other_id}/images"
    categories_url = f"{BASE}/categories"
    assert client.get(image_url).status_code == 401
    assert client.get(categories_url).status_code == 401

    monkeypatch.setattr(permissions, "_ENABLED_ROLES", permissions._ENABLED_ROLES | {"catalog_manager"})
    monkeypatch.setattr("app.utils.file_storage.UPLOAD_ROOT", tmp_path)

    async def catalog_actor():
        return SimpleNamespace(id=1, role=UserRole.CATALOG_MANAGER, is_active=True)

    original_admin = app.dependency_overrides.pop(get_current_super_admin)
    app.dependency_overrides[get_current_active_user] = catalog_actor
    app.dependency_overrides[get_optional_current_user] = catalog_actor
    push = AsyncMock(side_effect=AssertionError("Accounting push forbidden"))
    monkeypatch.setattr("app.services.hesabfa.item_push.ensure_product_in_hesabfa", push)
    try:
        assert client.get(categories_url).status_code == 403
        assert _without_accounting(client.get("/api/v1/categories/").json()["data"])
        assert _without_accounting(client.get("/api/v1/categories/tree").json())
        assert client.patch(f"{categories_url}/3", json={"meta_title": "no"}).status_code == 403
        assert client.post(
            f"{categories_url}/3/image", files={"file": ("category.png", _png(), "image/png")}
        ).status_code == 403
        assert client.put("/api/v1/categories/3", json={"meta_title": "no"}).status_code == 403
        assert client.post("/api/v1/categories/", json={"name": "no"}).status_code == 403
        assert client.delete("/api/v1/categories/3").status_code == 403

        assert client.post(image_url, json={
            "image_url": "https://8.8.8.8/one.jpg", "base_price": 1
        }).status_code == 422
        assert client.post(image_url, json={"image_url": "http://127.0.0.1/a.jpg"}).status_code == 400
        added = client.post(image_url, json={"image_url": "https://8.8.8.8/one.jpg"})
        assert added.status_code == 201
        assert set(added.json()) == {"product_id", "images"}
        first_id = added.json()["images"][0]["id"]
        assert added.json()["images"][0]["is_primary"]
        uploaded = client.post(
            f"{image_url}/upload",
            files={"file": ("product.png", _png(), "image/png")},
            data={"image_role": "exact_model"},
        )
        assert uploaded.status_code == 201
        second_id = uploaded.json()["images"][1]["id"]
        assert client.post(
            f"{image_url}/upload", files={"file": ("bad.png", b"invalid", "image/png")}
        ).status_code == 400
        other = client.post(other_url, json={"image_url": "https://8.8.8.8/other.jpg"})
        assert other.status_code == 201
        other_image_id = other.json()["images"][0]["id"]
        assert client.delete(f"{image_url}/{other_image_id}").status_code == 404
        assert client.patch(f"{image_url}/{other_image_id}/primary").status_code == 404
        assert client.patch(f"{image_url}/reorder", json={"image_ids": [first_id, first_id]}).status_code == 422
        assert client.patch(f"{image_url}/reorder", json={"image_ids": [first_id, other_image_id]}).status_code == 400

        reordered = client.patch(f"{image_url}/reorder", json={"image_ids": [second_id, first_id]})
        assert reordered.status_code == 200
        assert [row["id"] for row in reordered.json()["images"]] == [second_id, first_id]
        primary = client.patch(f"{image_url}/{second_id}/primary")
        assert primary.status_code == 200
        assert [row["id"] for row in primary.json()["images"] if row["is_primary"]] == [second_id]
        deleted = client.delete(f"{image_url}/{second_id}")
        assert deleted.status_code == 200
        assert [row["id"] for row in deleted.json()["images"]] == [first_id]
        assert deleted.json()["images"][0]["is_primary"]
        assert client.get(other_url).json()["images"][0]["id"] == other_image_id
        assert client.delete(f"/api/v1/products/{product_id}").status_code == 403
        assert client.post(f"/api/v1/products/{product_id}/images", json={
            "image_url": "https://8.8.8.8/no.jpg"
        }).status_code == 403
        assert client.get("/api/v1/hesabfa/sales-summary").status_code == 403
        push.assert_not_awaited()
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides.pop(get_optional_current_user, None)
        app.dependency_overrides[get_current_super_admin] = original_admin

    full = client.get(f"/api/v1/products/{product_id}", headers=super_admin_headers).json()
    assert full["base_price"] == "99.99"
    assert full["category_id"] == 3
    category = client.get("/api/v1/categories/slug/0-150mm-range", headers=super_admin_headers).json()
    assert category["hesabfa_category_code"] == "private-code"
    assert category["meta_title"] == account.json()["meta_title"]
    assert category["image_url"] == account.json()["image_url"]
    listed = client.get(categories_url, headers=super_admin_headers)
    assert listed.status_code == 200
    assert all("hesabfa_category_code" not in row for row in listed.json())
    result = client.patch(
        f"{categories_url}/3", json={"meta_title": "Corrected SEO"}, headers=super_admin_headers
    )
    assert result.status_code == 200
    assert result.json()["meta_title"] == "Corrected SEO"
    assert "hesabfa_category_code" not in result.json()
    assert client.patch(
        f"{categories_url}/3",
        json={"meta_title": "not applied", "hesabfa_category_code": "wrong"},
        headers=super_admin_headers,
    ).status_code == 422
    uploaded = client.post(
        f"{categories_url}/3/image", files={"file": ("category.png", _png(), "image/png")},
        headers=super_admin_headers,
    )
    assert uploaded.status_code == 201
    assert uploaded.json()["image_url"].startswith("/static/uploads/categories/3/")
