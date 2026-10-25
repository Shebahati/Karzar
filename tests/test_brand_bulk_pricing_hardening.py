"""Additional brand bulk pricing safety tests (Feature D)."""

from __future__ import annotations

import threading

from app.core.config import settings
from app.main import app
from fastapi.testclient import TestClient

from tests.test_brand_bulk_pricing import BASE, _confirm, _create_product, _preview


def _apply(client: TestClient, operation_id: int, headers: dict, idem: str):
    return client.post(
        f"{BASE}/operations/{operation_id}/apply",
        headers={**headers, "Idempotency-Key": idem},
    )


class TestBrandBulkPricingHardening:
    def test_original_price_drift_blocks_apply(
        self, super_admin_headers, step_up_headers, valid_product_data, monkeypatch
    ):
        client = TestClient(app)
        created = _create_product(
            client,
            super_admin_headers,
            valid_product_data,
            "BBP-ORIG-DRIFT",
            base_price="100",
            original_price="150",
        )
        preview = _preview(
            client,
            super_admin_headers,
            brand_id=1,
            mode="percent",
            direction="increase",
            amount="5",
        ).json()
        operation_id = _confirm(client, super_admin_headers, preview).json()["id"]
        client.put(
            f"/api/v1/products/{created['id']}",
            json={"original_price": "200"},
            headers=super_admin_headers,
        )
        monkeypatch.setattr(settings, "BRAND_BULK_PRICE_APPLY_ENABLED", True)
        resp = _apply(client, operation_id, step_up_headers, "bbp-orig-drift")
        assert resp.status_code == 409
        product = client.get(f"/api/v1/products/{created['id']}", headers=super_admin_headers)
        assert product.json()["base_price"] == "100"

    def test_new_product_in_brand_blocks_apply(
        self, super_admin_headers, step_up_headers, valid_product_data, monkeypatch
    ):
        client = TestClient(app)
        _create_product(client, super_admin_headers, valid_product_data, "BBP-COHORT-A", base_price="100")
        preview = _preview(
            client,
            super_admin_headers,
            brand_id=1,
            mode="percent",
            direction="increase",
            amount="10",
        ).json()
        operation_id = _confirm(client, super_admin_headers, preview).json()["id"]
        _create_product(client, super_admin_headers, valid_product_data, "BBP-COHORT-B", base_price="50")
        monkeypatch.setattr(settings, "BRAND_BULK_PRICE_APPLY_ENABLED", True)
        resp = _apply(client, operation_id, step_up_headers, "bbp-cohort-new")
        assert resp.status_code == 409

    def test_no_partial_price_write_when_one_line_drifts(
        self, super_admin_headers, step_up_headers, valid_product_data, monkeypatch
    ):
        client = TestClient(app)
        stable = _create_product(
            client, super_admin_headers, valid_product_data, "BBP-STABLE", base_price="100"
        )
        drifting = _create_product(
            client, super_admin_headers, valid_product_data, "BBP-DRIFT-2", base_price="100"
        )
        preview = _preview(
            client,
            super_admin_headers,
            brand_id=1,
            mode="percent",
            direction="increase",
            amount="10",
        ).json()
        operation_id = _confirm(client, super_admin_headers, preview).json()["id"]
        client.put(
            f"/api/v1/products/{drifting['id']}",
            json={"base_price": "500"},
            headers=super_admin_headers,
        )
        monkeypatch.setattr(settings, "BRAND_BULK_PRICE_APPLY_ENABLED", True)
        resp = _apply(client, operation_id, step_up_headers, "bbp-no-partial")
        assert resp.status_code == 409
        stable_after = client.get(f"/api/v1/products/{stable['id']}", headers=super_admin_headers)
        assert stable_after.json()["base_price"] == "100"

    def test_feature_flag_disabled_blocks_apply(
        self, super_admin_headers, step_up_headers, valid_product_data, monkeypatch
    ):
        client = TestClient(app)
        _create_product(client, super_admin_headers, valid_product_data, "BBP-FLAG", base_price="100")
        preview = _preview(
            client,
            super_admin_headers,
            brand_id=1,
            mode="percent",
            direction="increase",
            amount="10",
        ).json()
        operation_id = _confirm(client, super_admin_headers, preview).json()["id"]
        monkeypatch.setattr(settings, "BRAND_BULK_PRICE_APPLY_ENABLED", False)
        resp = _apply(client, operation_id, step_up_headers, "bbp-flag-off")
        assert resp.status_code == 403
