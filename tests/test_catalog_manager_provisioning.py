"""Guarded provisioning of the still-dormant catalog staff role."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.config import settings
from app.core.permissions import is_role_enabled
from app.core.security import hash_token
from app.crud import platform as crud_platform
from app.db.database import get_db
from app.db.models.user import User, UserRole
from app.main import app
from app.schemas.user_admin import CatalogManagerCreateRequest, CatalogManagerStatusRequest

client = TestClient(app)
BASE = "/api/v1/users/catalog-managers"
PAYLOAD = {"phone_number": "09127773491", "full_name": "Catalog test", "password": "Test-only-password-123!"}


def _step_up(headers):
    response = client.post("/api/v1/auth/verify-pin", json={"pin": settings.ADMIN_STEP_UP_PIN}, headers=headers)
    assert response.status_code == 200
    return {**headers, "X-Step-Up-Token": response.json()["secure_token"]}


@pytest.mark.parametrize("extra", [
    {"role": "super_admin"}, {"is_active": True}, {"token_version": 10},
    {"phone_number": "bad"}, {"full_name": "  "}, {"password": "x" * 73},
    {"password": "آ" * 37},
])
def test_create_payload_is_strict(extra):
    with pytest.raises(ValidationError):
        CatalogManagerCreateRequest.model_validate({**PAYLOAD, **extra})


@pytest.mark.parametrize("payload", [
    {}, {"is_active": "true"}, {"is_active": True, "role": "super_admin"},
    {"is_active": False, "password": "other-password"},
])
def test_status_payload_is_strict(payload):
    with pytest.raises(ValidationError):
        CatalogManagerStatusRequest.model_validate(payload)


async def _seed_refresh_and_read_version(user_id):
    async for db in app.dependency_overrides[get_db]():
        row = await db.scalar(select(User).where(User.id == user_id))
        assert row.role == UserRole.CATALOG_MANAGER
        assert row.hashed_password != PAYLOAD["password"]
        await crud_platform.store_refresh_token(
            db, user_id=user_id, token_hash=hash_token("test-only-catalog-refresh-token"),
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
        version = row.token_version
        await db.commit()
        return version


async def _assert_revoked(user_id, expected_version):
    async for db in app.dependency_overrides[get_db]():
        row = await db.scalar(select(User).where(User.id == user_id))
        assert row.token_version == expected_version
        assert row.is_active is False
        assert await crud_platform.get_valid_refresh_token(
            db, hash_token("test-only-catalog-refresh-token")
        ) is None


def test_staff_provisioning_is_guarded_and_sessions_revoked(super_admin_headers):
    assert not is_role_enabled("catalog_manager")
    assert client.post(BASE, json=PAYLOAD, headers=super_admin_headers).status_code == 403
    created = client.post(BASE, json=PAYLOAD, headers=_step_up(super_admin_headers))
    assert created.status_code == 201
    result = created.json()
    user_id = result["id"]
    assert result == {
        "id": user_id, "phone_number": PAYLOAD["phone_number"], "full_name": PAYLOAD["full_name"],
        "role": "catalog_manager", "is_active": False,
    }
    assert client.post(BASE, json=PAYLOAD, headers=_step_up(super_admin_headers)).status_code == 409
    assert client.patch(f"/api/v1/users/{user_id}", json={"is_active": True},
                        headers=_step_up(super_admin_headers)).status_code == 403
    assert client.delete(f"/api/v1/users/{user_id}", headers=_step_up(super_admin_headers)).status_code == 403
    activated = client.patch(f"{BASE}/{user_id}", json={"is_active": True},
                             headers=_step_up(super_admin_headers))
    assert activated.status_code == 200
    assert activated.json()["is_active"] is True
    # Account status cannot override the global dormant role.
    login = client.post("/api/v1/auth/login", data={"username": PAYLOAD["phone_number"], "password": PAYLOAD["password"]})
    assert login.status_code == 403
    assert "access_token" not in login.json()
    version = asyncio.run(_seed_refresh_and_read_version(user_id))
    disabled = client.patch(f"{BASE}/{user_id}", json={"is_active": False},
                            headers=_step_up(super_admin_headers))
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False
    asyncio.run(_assert_revoked(user_id, version + 1))
    audit = client.get("/api/v1/users/audit-logs/list", params={"entity_type": "user", "entity_id": str(user_id)}, headers=super_admin_headers)
    assert audit.status_code == 200
    actions = {entry["action"] for entry in audit.json()["data"]}
    assert {"catalog_manager_create", "catalog_manager_status"} <= actions
    assert PAYLOAD["password"] not in audit.text


def test_staff_lifecycle_does_not_target_nonstaff(super_admin_headers):
    listing = client.get("/api/v1/users", headers=super_admin_headers).json()["data"]
    admin_id = next(row["id"] for row in listing if row["role"] == "super_admin")
    result = client.patch(f"{BASE}/{admin_id}", json={"is_active": False}, headers=_step_up(super_admin_headers))
    assert result.status_code == 404
    assert client.get(f"/api/v1/users/{admin_id}", headers=super_admin_headers).json()["is_active"] is True


def test_customer_cannot_provision_staff(b2c_customer_headers):
    response = client.post(BASE, json=PAYLOAD, headers=b2c_customer_headers)
    assert response.status_code == 403
