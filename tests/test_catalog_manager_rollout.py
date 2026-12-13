"""Exercise the actual rollout flag and persisted staff identity end to end."""

from app.core.config import settings
from app.core.security import create_access_token
from app.main import app
from fastapi.testclient import TestClient

from tests.conftest import ADMIN_PHONE

API = "/api/v1"
STAFF = {
    "phone_number": "09127773494",
    "full_name": "Rollout test",
    "password": "Test-only-rollout-password-123!",
}
CATALOG = API + "/admin/catalog-content"


def test_catalog_rollout_login_permissions_and_revocation(override_database, valid_product_data, monkeypatch):
    # No auth dependency overrides: both admin and staff use real JWT identity.
    admin = TestClient(app)
    staff = TestClient(app)
    admin_headers = {"Authorization": f"Bearer {create_access_token(subject=ADMIN_PHONE)}"}

    def step_up():
        response = admin.post(f"{API}/auth/verify-pin", json={"pin": settings.ADMIN_STEP_UP_PIN}, headers=admin_headers)
        assert response.status_code == 200, response.text
        return {**admin_headers, "X-Step-Up-Token": response.json()["secure_token"]}

    def login():
        return staff.post(f"{API}/auth/login", data={
            "username": STAFF["phone_number"], "password": STAFF["password"],
        })

    def status(user_id, active):
        return admin.patch(
            f"{API}/users/catalog-managers/{user_id}",
            headers=step_up(), json={"is_active": active},
        )

    assert settings.CATALOG_MANAGER_ENABLED is False
    created = admin.post(f"{API}/users/catalog-managers", headers=step_up(), json=STAFF)
    assert created.status_code == 201, created.text
    user_id = created.json()["id"]
    assert created.json()["is_active"] is False
    assert login().status_code == 403
    assert status(user_id, True).status_code == 200
    assert login().status_code == 403  # Active account cannot bypass rollout OFF.

    product = admin.post(f"{API}/products/", headers=admin_headers, json=valid_product_data)
    assert product.status_code == 201, product.text
    product_id = product.json()["id"]
    product_url = f"{CATALOG}/products/{product_id}"

    monkeypatch.setattr(settings, "CATALOG_MANAGER_ENABLED", True)
    response = login()
    assert response.status_code == 200, response.text
    tokens = response.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = staff.get(f"{API}/auth/me", headers=headers)
    assert me.status_code == 200, me.text
    assert (me.json()["id"], me.json()["role"], me.json()["is_active"]) == (
        user_id, "catalog_manager", True,
    )

    for path in (f"{CATALOG}/products", f"{CATALOG}/statistics", f"{CATALOG}/articles", product_url):
        result = staff.get(path, headers=headers)
        assert result.status_code == 200, (path, result.text)

    changed = staff.patch(product_url, headers=headers, json={"description": "Catalog content edited"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["description"] == "Catalog content edited"
    assert staff.patch(product_url, headers=headers, json={"base_price": 1}).status_code == 422
    assert staff.put(f"{API}/products/{product_id}", headers=headers, json={"base_price": 1}).status_code == 403

    for path in (
        f"{API}/orders", f"{API}/orders/me", f"{API}/abandoned-carts",
        f"{API}/products/statistics", f"{API}/hesabfa/sales-summary",
        f"{API}/users", f"{API}/payments/capabilities",
        f"{CATALOG}/categories", f"{CATALOG}/technical-properties",
        f"{CATALOG}/products/{product_id}/asserted-facts",
        f"{API}/cms/contact-submissions",
    ):
        result = staff.get(path, headers=headers)
        assert result.status_code == 403, (path, result.text)

    rotated = staff.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert rotated.status_code == 200, rotated.text
    tokens = rotated.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    # Global OFF blocks already issued credentials on both auth entry points.
    monkeypatch.setattr(settings, "CATALOG_MANAGER_ENABLED", False)
    assert staff.get(f"{API}/auth/me", headers=headers).status_code == 403
    assert staff.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert admin.get(f"{API}/auth/me", headers=admin_headers).status_code == 200

    # Individual deactivation revokes sessions durably, even after global ON.
    assert status(user_id, False).status_code == 200
    monkeypatch.setattr(settings, "CATALOG_MANAGER_ENABLED", True)
    assert staff.get(f"{API}/auth/me", headers=headers).status_code in (401, 403)
    assert staff.post(f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert login().status_code == 403
    assert status(user_id, True).status_code == 200
    assert staff.get(f"{API}/auth/me", headers=headers).status_code == 401
    assert login().status_code == 200
