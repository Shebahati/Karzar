"""Nonfinancial statistics and serialization of legacy image writes."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.api.deps import get_current_active_user, get_current_super_admin
from app.core import permissions
from app.crud import product as crud_product
from app.db.models.product import Product
from app.db.models.user import UserRole
from app.main import app
from app.services.catalog_content_service import get_content_product
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError

from tests.conftest import USE_POSTGRES_TESTS, TestingSessionLocal

client = TestClient(app)
STATS = "/api/v1/admin/catalog-content/statistics"


def _create(data, headers, **changes):
    response = client.post("/api/v1/products/", json={**data, **changes}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_catalog_statistics(valid_product_data, super_admin_headers, monkeypatch):
    headers = super_admin_headers
    first = _create(valid_product_data, headers, description="A real description")
    second = _create(
        valid_product_data, headers, sku="STATS-002", name="Second", is_active=False
    )
    deleted = _create(
        valid_product_data, headers, sku="STATS-003", name="Deleted", description="Deleted"
    )
    for product_id, url in (
        (first, "https://8.8.8.8/one.jpg"),
        (second, "https://8.8.8.8/placeholder.jpg"),
    ):
        response = client.post(
            f"/api/v1/products/{product_id}/images", json={"image_url": url}, headers=headers
        )
        assert response.status_code == 201, response.text

    async def prepare_rows():
        async with TestingSessionLocal() as db:
            await db.execute(
                update(Product).where(Product.id == second).values(description="   ")
            )
            await db.execute(
                update(Product).where(Product.id == deleted).values(deleted_at=datetime.now(UTC))
            )
            await db.commit()

    asyncio.run(prepare_rows())
    expected = {
        "total_products": 2,
        "active_products": 1,
        "inactive_products": 1,
        "products_with_image": 1,
        "products_without_image": 1,
        "products_without_description": 1,
        "categories_with_products": 1,
        "brands_with_products": 1,
    }
    assert client.get(STATS).status_code == 401
    response = client.get(STATS, headers=headers)
    assert response.status_code == 200
    assert response.json() == expected

    monkeypatch.setattr(permissions, "_ENABLED_ROLES", permissions._ENABLED_ROLES | {"catalog_manager"})
    original_admin = app.dependency_overrides.pop(get_current_super_admin)

    async def catalog_actor():
        return SimpleNamespace(id=1, role=UserRole.CATALOG_MANAGER, is_active=True)

    async def customer_actor():
        return SimpleNamespace(id=1, role=UserRole.B2C_CUSTOMER, is_active=True)

    try:
        app.dependency_overrides[get_current_active_user] = catalog_actor
        response = client.get(STATS)
        assert response.status_code == 200
        assert response.json() == expected
        for path in (
            "/api/v1/products/statistics", "/api/v1/orders",
            "/api/v1/abandoned-carts", "/api/v1/hesabfa/sales-summary",
        ):
            assert client.get(path).status_code == 403
        app.dependency_overrides[get_current_active_user] = customer_actor
        assert client.get(STATS).status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides[get_current_super_admin] = original_admin


def test_legacy_image_writes_take_owner_lock(valid_product_data, super_admin_headers, monkeypatch):
    headers = super_admin_headers
    product_id = _create(valid_product_data, headers)
    base = f"/api/v1/products/{product_id}/images"
    lock = AsyncMock(wraps=crud_product.lock_product_image_owner)
    monkeypatch.setattr(crud_product, "lock_product_image_owner", lock)

    added = client.post(base, json={"image_url": "https://8.8.8.8/one.jpg"}, headers=headers)
    assert added.status_code == 201
    # The legacy URL response can reuse the pre-write ORM image collection.
    # Check persisted state using a fresh request, not that cached collection.
    read_url = f"/api/v1/admin/catalog-content/products/{product_id}/images"
    persisted = client.get(read_url, headers=headers)
    assert persisted.status_code == 200
    images = persisted.json()["images"]
    assert len(images) == 1
    assert images[0]["url"] == "https://8.8.8.8/one.jpg"
    image_id = images[0]["id"]
    assert client.patch(
        f"{base}/reorder", json={"image_ids": [image_id, image_id]}, headers=headers
    ).status_code == 400
    assert client.patch(
        f"{base}/reorder", json={"image_ids": [image_id]}, headers=headers
    ).status_code == 200
    assert client.patch(f"{base}/{image_id}/primary", headers=headers).status_code == 200
    assert client.delete(f"{base}/{image_id}", headers=headers).status_code == 204
    assert client.get(read_url, headers=headers).json()["images"] == []
    assert lock.await_count == 5
    assert all(call.args[1] == product_id for call in lock.await_args_list)


@pytest.mark.skipif(not USE_POSTGRES_TESTS, reason="Row locks require PostgreSQL")
def test_legacy_and_restricted_share_postgres_owner_lock(valid_product_data, super_admin_headers):
    product_id = _create(valid_product_data, super_admin_headers)

    async def check_locks():
        stmt = select(Product.id).where(Product.id == product_id).with_for_update(nowait=True)
        async with TestingSessionLocal() as first, TestingSessionLocal() as second:
            await crud_product.lock_product_image_owner(first, product_id)
            with pytest.raises(DBAPIError) as error:
                await second.execute(stmt)
            assert getattr(error.value.orig, "sqlstate", None) == "55P03"
            await second.rollback()
            await first.commit()

            assert (await get_content_product(second, product_id, lock=True)).id == product_id
            with pytest.raises(DBAPIError) as error:
                await first.execute(stmt)
            assert getattr(error.value.orig, "sqlstate", None) == "55P03"
            await first.rollback()
            await second.commit()

    asyncio.run(check_locks())
