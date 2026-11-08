"""Abandoned cart V1: detection, ordering, guest privacy, activity timestamps."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from app.core.config import settings
from app.core.security import create_access_token
from app.crud import platform as crud_platform
from decimal import Decimal

from app.db.models.commerce import Order, OrderMode, OrderStatus, PaymentStatus
from app.db.models.platform import Cart, CartLane
from app.db.models.product import Product
from app.db.models.user import User
from app.main import app
from fastapi.testclient import TestClient
from sqlalchemy import select

from tests.conftest import TestingSessionLocal, customer_auth_headers

client = TestClient(app)


def _create_product(super_admin_headers, valid_product_data, *, sku: str) -> int:
    response = client.post(
        "/api/v1/products/",
        json={**valid_product_data, "sku": sku, "is_available": True},
        headers=super_admin_headers,
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _age_cart(cart_id: int, *, hours: int) -> None:
    async with TestingSessionLocal() as session:
        cart = await session.get(Cart, cart_id)
        assert cart is not None
        cart.updated_at = datetime.now(UTC) - timedelta(hours=hours)
        await session.commit()


async def _cart_id_for_user(phone: str) -> int:
    async with TestingSessionLocal() as session:
        user = (
            await session.execute(select(User).where(User.phone_number == phone))
        ).scalar_one()
        cart = (
            await session.execute(
                select(Cart).where(Cart.user_id == user.id, Cart.lane == CartLane.PURCHASE)
            )
        ).scalar_one()
        return cart.id


@pytest.mark.usefixtures("override_database")
def test_abandoned_carts_items_visible_in_api(super_admin_headers, valid_product_data):
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-ITEMS")
    guest = "guest-token-abandoned-items-32ch!xx"
    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest},
        json={"lane": "purchase", "product_id": pid, "quantity": 2},
    )
    cid = asyncio.run(_get_guest_cart_id(guest))
    asyncio.run(_age_cart(cid, hours=30))

    resp = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 24, "limit": 50},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["meta"]["total_count"] >= 1
    row = next(c for c in body["data"] if c["is_guest"])
    assert len(row["items"]) >= 1
    item = row["items"][0]
    assert item["product_name"]
    assert item["quantity"] == 2
    assert item["product_sku"]
    assert "guest_token" not in resp.text


async def _get_guest_cart_id(guest_token: str) -> int:
    async with TestingSessionLocal() as session:
        cart = await crud_platform.get_cart_with_items(
            session, lane=CartLane.PURCHASE, guest_token=guest_token
        )
        assert cart is not None
        return cart.id


@pytest.mark.usefixtures("override_database")
def test_returning_customer_with_paid_order_still_listed(
    super_admin_headers, valid_product_data, monkeypatch
):
    monkeypatch.setattr(settings, "OTP_DEV_ECHO", True)
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-PAID")
    phone = "09126660001"
    headers = customer_auth_headers(phone)

    client.put(
        "/api/v1/cart/items",
        headers=headers,
        json={"lane": "purchase", "product_id": pid, "quantity": 1},
    )
    cart_id = asyncio.run(_cart_id_for_user(phone))

    async def _seed_paid_order():
        async with TestingSessionLocal() as session:
            user = (
                await session.execute(select(User).where(User.phone_number == phone))
            ).scalar_one()
            session.add(
                Order(
                    tracking_code="ABN-PAID-TC-001",
                    user_id=user.id,
                    mode=OrderMode.PURCHASE,
                    status=OrderStatus.PAID.value,
                    payment_status=PaymentStatus.PAID.value,
                    customer_full_name="Paid User",
                    customer_phone=phone,
                    customer_is_guest=False,
                    estimated_total=Decimal("1000"),
                )
            )
            await session.commit()

    asyncio.run(_seed_paid_order())
    asyncio.run(_age_cart(cart_id, hours=30))

    resp = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 24},
    )
    assert resp.status_code == 200
    ids = {row["cart_id"] for row in resp.json()["data"]}
    assert cart_id in ids


@pytest.mark.usefixtures("override_database")
def test_ordering_newest_first(super_admin_headers, valid_product_data):
    p1 = _create_product(super_admin_headers, valid_product_data, sku="ABN-OLD")
    p2 = _create_product(super_admin_headers, valid_product_data, sku="ABN-NEW")

    guest_old = "guest-token-abandoned-old-sort-32char!"
    guest_new = "guest-token-abandoned-new-sort-32char!"

    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest_old},
        json={"lane": "purchase", "product_id": p1, "quantity": 1},
    )
    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest_new},
        json={"lane": "purchase", "product_id": p2, "quantity": 1},
    )
    old_id = asyncio.run(_get_guest_cart_id(guest_old))
    new_id = asyncio.run(_get_guest_cart_id(guest_new))
    asyncio.run(_age_cart(old_id, hours=48))
    asyncio.run(_age_cart(new_id, hours=25))

    async def _touch_new():
        async with TestingSessionLocal() as session:
            cart = await session.get(Cart, new_id)
            cart.updated_at = datetime.now(UTC) - timedelta(hours=25)
            await session.commit()

    asyncio.run(_touch_new())

    resp = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 24, "limit": 10},
    )
    ids = [row["cart_id"] for row in resp.json()["data"]]
    assert ids.index(new_id) < ids.index(old_id)


@pytest.mark.usefixtures("override_database")
def test_cart_item_mutation_refreshes_parent_timestamp(
    super_admin_headers, valid_product_data
):
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-TOUCH")
    guest = "guest-token-abandoned-touch-ts-32chars!"
    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest},
        json={"lane": "purchase", "product_id": pid, "quantity": 1},
    )
    cart_id = asyncio.run(_get_guest_cart_id(guest))
    asyncio.run(_age_cart(cart_id, hours=30))

    async def _read_updated():
        async with TestingSessionLocal() as session:
            cart = await session.get(Cart, cart_id)
            return cart.updated_at

    before = asyncio.run(_read_updated())

    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest},
        json={"lane": "purchase", "product_id": pid, "quantity": 2},
    )
    after = asyncio.run(_read_updated())
    assert after > before


@pytest.mark.usefixtures("override_database")
def test_pagination_total_matches_nonempty(super_admin_headers, valid_product_data):
    for i in range(3):
        pid = _create_product(super_admin_headers, valid_product_data, sku=f"ABN-PG-{i}")
        guest = f"guest-token-abandoned-pg-{i:02d}-32chars!!!"
        client.put(
            "/api/v1/cart/items",
            headers={"X-Cart-Token": guest},
            json={"lane": "purchase", "product_id": pid, "quantity": 1},
        )
        cid = asyncio.run(_get_guest_cart_id(guest))
        asyncio.run(_age_cart(cid, hours=30))

    page1 = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 24, "limit": 2, "skip": 0},
    ).json()
    page2 = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 24, "limit": 2, "skip": 2},
    ).json()
    assert page1["meta"]["total_count"] >= 3
    assert len(page1["data"]) <= 2
    assert len({row["cart_id"] for row in page1["data"]} & {row["cart_id"] for row in page2["data"]}) == 0


@pytest.mark.usefixtures("override_database")
def test_no_guest_token_in_response(super_admin_headers, valid_product_data):
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-LEAK")
    token = "guest-secret-token-no-leak-32chars!!!"
    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": token},
        json={"lane": "purchase", "product_id": pid, "quantity": 1},
    )
    cid = asyncio.run(_get_guest_cart_id(token))
    asyncio.run(_age_cart(cid, hours=40))
    resp = client.get("/api/v1/abandoned-carts", headers=super_admin_headers)
    assert token not in resp.text


@pytest.mark.usefixtures("override_database")
def test_checkout_clears_purchase_cart(super_admin_headers, valid_product_data, monkeypatch):
    monkeypatch.setattr(settings, "OTP_DEV_ECHO", True)
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-CLR")
    headers = customer_auth_headers("09127770002")
    client.put(
        "/api/v1/cart/items",
        headers=headers,
        json={"lane": "purchase", "product_id": pid, "quantity": 1},
    )
    checkout = client.post(
        "/api/v1/checkout",
        json={
            "mode": "purchase",
            "customer": {"full_name": "Checkout", "phone": "09127770002"},
            "items": [{"product_id": pid, "quantity": 1}],
        },
        headers=headers,
    )
    assert checkout.status_code == 201, checkout.text
    resp = client.get(
        "/api/v1/abandoned-carts",
        headers=super_admin_headers,
        params={"inactive_hours": 1},
    )
    cart_ids = {row["cart_id"] for row in resp.json()["data"]}
    cart_id = asyncio.run(_cart_id_for_user("09127770002"))
    assert cart_id not in cart_ids or resp.json()["meta"]["total_count"] == 0


@pytest.mark.usefixtures("override_database")
def test_missing_product_row_still_returned(super_admin_headers, valid_product_data):
    pid = _create_product(super_admin_headers, valid_product_data, sku="ABN-MISS")
    guest = "guest-token-abandoned-missing-32chars!!"
    client.put(
        "/api/v1/cart/items",
        headers={"X-Cart-Token": guest},
        json={"lane": "purchase", "product_id": pid, "quantity": 1},
    )
    cid = asyncio.run(_get_guest_cart_id(guest))
    asyncio.run(_age_cart(cid, hours=30))

    async def _delete_product():
        async with TestingSessionLocal() as session:
            product = await session.get(Product, pid)
            product.deleted_at = datetime.now(UTC)
            await session.commit()

    asyncio.run(_delete_product())
    resp = client.get("/api/v1/abandoned-carts", headers=super_admin_headers)
    row = next(c for c in resp.json()["data"] if c["cart_id"] == cid)
    assert row["items"][0]["is_missing_product"] is True
