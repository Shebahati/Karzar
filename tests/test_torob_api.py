"""Torob adapter route/presenter/query regression tests using synthetic data only."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from app.api.endpoints import torob
from app.core.config import settings
from app.db.database import get_db
from app.main import app
from app.schemas.torob import TorobProductsResponse
from app.services.torob.auth import AuthFailure
from app.services.torob.contract import Query
from app.services.torob.presenter import present_product
from app.services.torob.service import list_products
from fastapi.testclient import TestClient

NOW = datetime(2026, 12, 29, tzinfo=UTC)
ENDPOINT = "/api/v1/integrations/torob/products"


@pytest.fixture(autouse=True)
def config(monkeypatch):
    monkeypatch.setattr(settings, "TOROB_API_ENABLED", True)
    monkeypatch.setattr(settings, "TOROB_API_AUDIENCE", "api.karzartools.com")
    monkeypatch.setattr(settings, "TOROB_PUBLIC_SITE_ORIGIN", "https://www.karzartools.com")
    monkeypatch.setattr(settings, "STOREFRONT_REQUIRE_MATERIALIZED_IMAGES", False)
    monkeypatch.setattr(settings, "PUBLIC_ASSET_BASE", "https://api.karzartools.com")
    monkeypatch.setattr(settings, "PUBLIC_THROTTLE_TOROB_MAX", 5000)


def product(pid=123, **kwargs):
    values = dict(
        id=pid, sku="SKU", slug=f"item-{pid}", name="کولیس", is_active=True,
        deleted_at=None, is_available=True, base_price=Decimal("1250000.00"),
        original_price=Decimal("1300000"), warranty_text="۱۲ ماه", short_description="توضیح",
        category=SimpleNamespace(name="کولیس"), created_at=NOW, updated_at=NOW,
        specifications={"technical_specs": {"دقت": "0.01"}, "private_internal": "DO NOT EXPORT"},
        images=[
            SimpleNamespace(id=1, image_role="exact_model", image_url="/static/uploads/products/1/ok.webp", is_primary=True, display_order=0),
            SimpleNamespace(id=2, image_role="family_representative", image_url="/static/uploads/products/1/family.webp", is_primary=False, display_order=1),
        ],
    )
    return SimpleNamespace(**(values | kwargs))


def test_present_public():
    row = present_product(product())
    assert row.page_unique == "123"
    assert row.current_price == 1250000 and row.old_price == 1300000
    assert row.availability is True and row.guarantee == "۱۲ ماه"
    assert row.page_url == "https://www.karzartools.com/product/item-123"
    assert row.image_links == ["https://api.karzartools.com/static/uploads/products/1/ok.webp"]
    assert row.spec == {"دقت": "0.01", "شناسه کالا": "SKU"}
    assert row.date_added.utcoffset() is not None


@pytest.mark.parametrize("price", [None, Decimal("0"), Decimal("-1"), Decimal("5.1")])
def test_no_free_offer(price):
    row = present_product(product(base_price=price))
    assert row.availability is False and row.current_price == 0 and row.old_price is None


def test_hidden_and_invalid_image():
    assert present_product(product(is_active=False)) is None
    assert present_product(product(deleted_at=NOW)) is None
    assert present_product(product(images=[])) is None
    assert present_product(product(slug="999")) is None
    row = present_product(product(is_available=False))
    assert row.availability is False and row.current_price == 0


@pytest.fixture
def http(monkeypatch):
    async def override():
        yield object()
    old = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    monkeypatch.setattr(torob, "enforce_public_throttle", AsyncMock())
    try:
        # Do not enter lifespan or start real services.
        yield TestClient(app, base_url="https://api.karzartools.com")
    finally:
        if old is None:
            app.dependency_overrides.pop(get_db, None)
        else:
            app.dependency_overrides[get_db] = old


def test_http_disabled_and_unauthorized(http, monkeypatch):
    called = AsyncMock()
    monkeypatch.setattr(torob, "list_products", called)
    monkeypatch.setattr(settings, "TOROB_API_ENABLED", False)
    assert http.post(ENDPOINT, json={}).status_code == 404
    monkeypatch.setattr(settings, "TOROB_API_ENABLED", True)
    assert http.post(ENDPOINT, json={}).status_code == 401
    assert http.post(ENDPOINT, json={}, headers={"X-Torob-Token": "invalid", "X-Torob-Token-Version": "1"}).status_code == 401
    called.assert_not_awaited()


def test_http_rejection_diagnostics_do_not_change_response(http, monkeypatch):
    log = Mock()
    called = AsyncMock()
    monkeypatch.setattr(torob, "record_auth_rejection", log)
    monkeypatch.setattr(torob, "list_products", called)
    for headers, reason in (
        ({}, AuthFailure.TOKEN_HEADER_MISSING),
        ({"X-Torob-Token": "DO_NOT_LOG_TOKEN"}, AuthFailure.VERSION_HEADER_MISSING),
        ([("X-Torob-Token", "a"), ("X-Torob-Token", "b"), ("X-Torob-Token-Version", "1")],
         AuthFailure.TOKEN_HEADER_DUPLICATE),
        ([("X-Torob-Token", "a"), ("X-Torob-Token-Version", "1"), ("X-Torob-Token-Version", "1")],
         AuthFailure.VERSION_HEADER_DUPLICATE),
        ({"Host": "wrong.example", "X-Torob-Token": "DO_NOT_LOG_TOKEN",
          "X-Torob-Token-Version": "1"}, AuthFailure.HOST_MISMATCH),
    ):
        response = http.post(ENDPOINT, json={}, headers=headers)
        assert response.status_code == 401
        assert response.json() == {"error": "unauthorized"}
        log.assert_called_with(reason)
    called.assert_not_awaited()


def test_http_documented_error_and_response(http, monkeypatch):
    monkeypatch.setattr(torob, "verify_torob_token", lambda *_: True)
    called = AsyncMock(return_value=TorobProductsResponse(current_page=1, total=1, max_pages=1, products=[present_product(product())]))
    monkeypatch.setattr(torob, "list_products", called)
    headers = {"X-Torob-Token": "synthetic", "X-Torob-Token-Version": "1"}
    invalid = http.post(ENDPOINT, json={"page": 1}, headers=headers)
    assert invalid.status_code == 400
    assert set(invalid.json()) == {"error"}
    wrong_host = http.post(ENDPOINT, json={"page": 1}, headers=headers | {"Host": "wrong.example"})
    assert wrong_host.status_code == 401
    called.assert_not_awaited()
    result = http.post(ENDPOINT, json={"page": 1, "sort": "date_added_desc"}, headers=headers)
    assert result.status_code == 200
    assert result.json()["products"][0]["current_price"] == 1250000
    assert result.json()["api_version"] == "torob_api_v3"
    called.assert_awaited_once()


@pytest.mark.asyncio
async def test_exact_pagination_and_no_write(monkeypatch):
    # Query projection simulates 101 eligible records plus one bad image and a duplicate.
    products = [product(i) for i in range(101, 0, -1)]
    projection = [(p.id, p.slug, p.name, NOW, NOW, p.images[0].image_url, "exact_model") for p in products]
    projection.insert(0, (102, "bad", "بدون تصویر", NOW, NOW, "placeholder.webp", "exact_model"))
    projection.append(projection[-1])
    first = SimpleNamespace(all=lambda: projection)
    second = SimpleNamespace(all=lambda: [(p, None) for p in products[:100]])
    db = SimpleNamespace(execute=AsyncMock(side_effect=[None, first, second]))
    response = await list_products(db, Query(mode="cursor"))
    assert response.total is None and response.max_pages is None
    assert len(response.products) == 100
    assert response.next_cursor == "2"
    assert db.execute.await_count == 3

    db.execute = AsyncMock(side_effect=[None, first, SimpleNamespace(all=lambda: [(products[-1], None)])])
    response = await list_products(db, Query(mode="page", page=2, sort="product_id_desc"))
    assert response.total == 101 and response.max_pages == 2
    assert [row.page_unique for row in response.products] == ["1"]


def test_source_timestamp_uses_latest():
    later = NOW + timedelta(hours=1)
    assert present_product(product(), source_updated_at=later).date_updated == later
    assert present_product(product(updated_at=later), source_updated_at=NOW).date_updated == later
    assert present_product(product(id=0)) is None


def test_reviewed_legacy_identity_mapping():
    from app.services.torob.contract import (
        LEGACY_PAGE_UNIQUES,
        page_unique_for_product,
        product_id_for_page_unique,
    )
    from app.services.torob.service import _lookup_filters
    from app.services.torob.webhook import Item

    expected = {
        1486: "4911-8105",
        3470: "1205-1502",
        3474: "1106-1002",
        3647: "3647_oldpWTkmE",
        3896: "1106-1005",
        3899: "1110-150A",
        3900: "1110-300A",
        3904: "1205-150S",
        6532: "SDC-DR230",
        6533: "CBN-DR230",
        6534: "CBN-DR313",
        6535: "SDC-DR313",
    }
    assert dict(LEGACY_PAGE_UNIQUES) == expected
    assert len(set(expected.values())) == 12
    for pid, unique in expected.items():
        row = present_product(product(pid, slug="renamed", sku="new-sku", is_available=False))
        assert row.page_unique == unique and row.availability is False
        assert Item(pid, row.page_url).wire()["page_unique"] == unique
        assert product_id_for_page_unique(unique) == pid
        assert product_id_for_page_unique(str(pid)) is None
        assert product_id_for_page_unique(" " + unique) is None
        assert present_product(product(pid, images=[])) is None
        assert present_product(product(pid, is_active=False)) is None
    assert product_id_for_page_unique("3647_oldpwtkme") is None
    assert product_id_for_page_unique("1110-150a") is None
    assert product_id_for_page_unique("17") == 17
    assert page_unique_for_product(17) == "17"
    assert product_id_for_page_unique("017") is None
    assert product_id_for_page_unique("unknown") is None
    query = Query(mode="uniques", values=("1106-1002", "3474", "17", "unknown"))
    assert list(_lookup_filters(query).compile().params.values()) == [[3474, 17]]
    assert list(_lookup_filters(Query(mode="uniques", values=("3474",))).compile().params.values()) == [[]]
