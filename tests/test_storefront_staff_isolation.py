"""Restricted staff must not inherit storefront customer account privileges."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from app.api.deps import get_current_storefront_user, get_optional_storefront_user
from app.core import permissions
from app.core.security import create_access_token
from app.db.database import get_db
from app.db.models.user import UserRole
from app.main import app
from fastapi import HTTPException
from fastapi.testclient import TestClient

client = TestClient(app)


@pytest.mark.parametrize("role", [UserRole.SUPER_ADMIN, UserRole.B2B_CUSTOMER, UserRole.B2C_CUSTOMER])
def test_existing_storefront_roles_unchanged(role):
    user = SimpleNamespace(role=role)
    assert asyncio.run(get_current_storefront_user(user)) is user
    assert asyncio.run(get_optional_storefront_user(user)) is user


def test_guest_and_unknown_role_handling():
    assert asyncio.run(get_optional_storefront_user(None)) is None
    for role in (UserRole.CATALOG_MANAGER, "future_staff"):
        for guard in (get_current_storefront_user, get_optional_storefront_user):
            with pytest.raises(HTTPException) as caught:
                asyncio.run(guard(SimpleNamespace(role=role)))
            assert caught.value.status_code == 403


@pytest.mark.parametrize(("method", "path"), [
    ("GET", "/cart"),
    ("PUT", "/cart/items"),
    ("DELETE", "/cart/items/1"),
    ("DELETE", "/cart"),
    ("POST", "/cart/merge"),
    ("POST", "/checkout"),
    ("GET", "/orders/me"),
    ("POST", "/payments/init"),
    ("POST", "/payments/verify"),
    ("GET", "/shipping/cities"),
    ("POST", "/shipping/quotes"),
    ("POST", "/products/1/comments"),
])
def test_enabled_staff_cannot_use_customer_routes(monkeypatch, method, path):
    # Enable the role only in this test. Exercise real Bearer authentication;
    # the mock DB supplies the persisted identity and must not reach route logic.
    monkeypatch.setattr(permissions, "_ENABLED_ROLES", permissions._ENABLED_ROLES | {"catalog_manager"})
    staff = SimpleNamespace(
        id=1, role=UserRole.CATALOG_MANAGER, is_active=True,
        token_version=0, phone_number="09127773493",
    )
    db = AsyncMock()
    result = Mock()
    result.scalars.return_value.first.return_value = staff
    db.execute.return_value = result

    async def override_db():
        yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, override_db)
    headers = {
        "Authorization": f"Bearer {create_access_token(subject=staff.phone_number)}",
        # An alternative guest-cart identity must not bypass the staff guard.
        "X-Cart-Token": "a" * 32,
    }
    response = client.request(method, f"/api/v1{path}", headers=headers, json={})
    assert response.status_code == 403, response.text
    # Auth lookup is the only DB query and no business mutation can run.
    assert db.execute.await_count == 1
    db.commit.assert_not_awaited()
    db.flush.assert_not_awaited()
