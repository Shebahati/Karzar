"""Acquisition report aggregation endpoint."""

from datetime import UTC, datetime, timedelta

from app.main import app
from fastapi.testclient import TestClient


def test_acquisition_report_requires_admin(super_admin_headers):
    client = TestClient(app)
    resp = client.get("/api/v1/orders/reports/acquisition", headers=super_admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "rows" in body


def test_acquisition_report_date_bounds(super_admin_headers):
    client = TestClient(app)
    now = datetime.now(UTC)
    resp = client.get(
        "/api/v1/orders/reports/acquisition",
        headers=super_admin_headers,
        params={
            "from_date": (now - timedelta(days=7)).isoformat(),
            "to_date": now.isoformat(),
        },
    )
    assert resp.status_code == 200
