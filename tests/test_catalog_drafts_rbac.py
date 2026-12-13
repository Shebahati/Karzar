"""Draft-only CMS and knowledge permission regression tests."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from app.api.deps import get_current_active_user, get_current_super_admin
from app.core import permissions
from app.db.database import get_db
from app.db.models.knowledge import KnowledgeFact, KnowledgePropertyDefinition
from app.db.models.user import UserRole
from app.main import app
from app.schemas.catalog_drafts import (
    CatalogArticleCreate,
    CatalogArticlePatch,
    CatalogFactCreate,
    CatalogFactPatch,
)
from fastapi.testclient import TestClient
from pydantic import ValidationError

client = TestClient(app)
BASE = "/api/v1/admin/catalog-content"
ARTICLE = {"slug": "content-draft", "title": "Title", "excerpt": "Summary"}


@pytest.mark.parametrize(
    "model,payload",
    [
        (CatalogArticleCreate, {**ARTICLE, "is_published": True}),
        (CatalogArticleCreate, {**ARTICLE, "published_at": "2026-01-01T00:00:00Z"}),
        (CatalogArticlePatch, {"title": "allowed", "is_published": False}),
        (CatalogArticlePatch, {"slug": "new-identity"}),
        (CatalogArticlePatch, {"blocks": [{"type": "paragraph", "text": "a", "price": 1}]}),
        (CatalogArticlePatch, {"title": None}),
        (CatalogFactCreate, {"definition_id": "test", "value": 1, "source_id": "ref", "status": "published"}),
        (CatalogFactPatch, {"value": {"min": 0, "max": 10, "price": 1}}),
        (CatalogFactPatch, {"definition_id": "other", "value": 1}),
        (CatalogFactPatch, {"value": None}),
    ],
)
def test_draft_payload_denials(model, payload):
    with pytest.raises(ValidationError):
        model.model_validate(payload)


async def _seed_fact_definitions(product_id):
    async for db in app.dependency_overrides[get_db]():
        db.add_all([
            KnowledgePropertyDefinition(
                definition_id="rbac-material", key="material",
                data_type="string", label_fa="جنس", label_en="Material",
                status="active", customer_facing=True, version="1", validation={},
            ),
            KnowledgePropertyDefinition(
                definition_id="rbac-accuracy", key="accuracy",
                data_type="number", label_fa="دقت", label_en="Accuracy",
                status="active", customer_facing=True, version="1", validation={},
            ),
            KnowledgePropertyDefinition(
                definition_id="rbac-cost", key="internal_cost",
                data_type="number", label_fa="هزینه", label_en="Cost",
                status="active", customer_facing=True, version="1", validation={},
            ),
        ])
        await db.flush()
        fact = KnowledgeFact(
            entity_id=product_id, definition_id="rbac-accuracy", value=1,
            status="published", source_id="private-source", recorded_at=datetime.now(UTC),
            recorder="user:1",
        )
        db.add(fact)
        await db.flush()
        fact_id = fact.id
        await db.commit()
        return fact_id


def test_catalog_draft_lifecycle_and_boundaries(
    super_admin_headers, valid_product_data, monkeypatch
):
    live = client.post(
        "/api/v1/cms/articles",
        json={**ARTICLE, "slug": "published-article", "is_published": True,
              "published_at": "2026-01-01T00:00:00Z"},
        headers=super_admin_headers,
    )
    assert live.status_code == 201
    live_id = live.json()["id"]
    legacy = client.post(
        "/api/v1/cms/articles",
        json={**ARTICLE, "slug": "legacy-draft", "is_published": False,
              "published_at": "2026-01-01T00:00:00Z",
              "blocks": [{"type": "legacy", "private": "keep"}]},
        headers=super_admin_headers,
    )
    assert legacy.status_code == 201
    legacy_id = legacy.json()["id"]
    created_product = client.post(
        "/api/v1/products/", json=valid_product_data, headers=super_admin_headers
    )
    assert created_product.status_code == 201
    product_id = created_product.json()["id"]
    published_fact_id = asyncio.run(_seed_fact_definitions(product_id))

    articles = f"{BASE}/articles"
    facts = f"{BASE}/products/{product_id}/asserted-facts"
    assert client.get(articles).status_code == 401
    assert client.get(facts).status_code == 401

    # The catalog-only knowledge DTOs remain usable by the super admin.
    properties = client.get(f"{BASE}/technical-properties", headers=super_admin_headers)
    assert properties.status_code == 200
    assert "rbac-cost" not in {row["definition_id"] for row in properties.json()}
    assert client.get(facts, headers=super_admin_headers).json() == []
    assert client.patch(
        f"{BASE}/asserted-facts/{published_fact_id}", json={"value": 2},
        headers=super_admin_headers,
    ).status_code == 404
    assert client.post(facts, json={
        "definition_id": "rbac-cost", "value": 5, "source_id": "ref",
    }, headers=super_admin_headers).status_code == 404
    assertion = client.post(facts, json={
        "definition_id": "rbac-material", "value": "Steel", "source_id": "catalog",
    }, headers=super_admin_headers)
    assert assertion.status_code == 201
    fact_id = assertion.json()["id"]
    assert assertion.json()["status"] == "asserted"
    assert "source_id" not in assertion.json()
    assert "recorder" not in assertion.json()
    result = client.patch(
        f"{BASE}/asserted-facts/{fact_id}", json={"value": "Carbide"},
        headers=super_admin_headers,
    )
    assert result.status_code == 200
    assert result.json()["value"] == "Carbide"

    monkeypatch.setattr(permissions, "_ENABLED_ROLES", permissions._ENABLED_ROLES | {"catalog_manager"})

    async def catalog_actor():
        return SimpleNamespace(id=1, role=UserRole.CATALOG_MANAGER, is_active=True)

    original_admin = app.dependency_overrides.pop(get_current_super_admin)
    app.dependency_overrides[get_current_active_user] = catalog_actor
    try:
        assert client.get(f"{articles}/{live_id}").status_code == 404
        assert client.patch(f"{articles}/{live_id}", json={"title": "no"}).status_code == 404
        listed = client.get(articles)
        assert listed.status_code == 200
        assert [row["id"] for row in listed.json()["items"]] == [legacy_id]
        assert listed.json()["items"][0]["blocks"] is None
        assert client.patch(
            f"{articles}/{legacy_id}", json={"blocks": [{"type": "paragraph", "text": "no"}]}
        ).status_code == 409
        draft = client.post(articles, json={
            **ARTICLE, "blocks": [{"type": "paragraph", "text": "Draft text"}],
        })
        assert draft.status_code == 201
        article_id = draft.json()["id"]
        assert draft.json()["is_published"] is False
        assert client.get("/api/v1/articles/content-draft").status_code == 404
        assert client.patch(
            f"{articles}/{article_id}", json={"title": "not applied", "is_published": True}
        ).status_code == 422
        assert client.patch(
            f"{articles}/{article_id}", json={"title": "Updated"}
        ).json()["title"] == "Updated"
        assert client.put(
            f"/api/v1/cms/articles/{article_id}", json={"is_published": True}
        ).status_code == 403
        assert client.delete(f"/api/v1/cms/articles/{article_id}").status_code == 403
        assert client.get("/api/v1/cms/contact-submissions").status_code == 403

        assert client.get(f"{BASE}/technical-properties").status_code == 403
        assert client.get(facts).status_code == 403
        assert client.patch(
            f"{BASE}/asserted-facts/{published_fact_id}", json={"value": 2}
        ).status_code == 403
        assert client.post(facts, json={
            "definition_id": "rbac-material", "value": "Steel", "source_id": "catalog",
        }).status_code == 403
        assert client.patch(
            f"{BASE}/asserted-facts/{fact_id}", json={"value": "denied"}
        ).status_code == 403
        assert client.post(
            f"/api/v1/knowledge/facts/{fact_id}/publish", json={"change_reason": "no"}
        ).status_code == 403
        assert client.put(f"/api/v1/knowledge/facts/{fact_id}", json={"value": "no"}).status_code == 403
        assert client.get(f"/api/v1/knowledge/facts/{fact_id}/revisions").status_code == 403
        assert client.get("/api/v1/knowledge/facts/{fact_id}").status_code == 403
        assert client.get("/api/v1/hesabfa/sales-summary").status_code == 403
    finally:
        app.dependency_overrides.pop(get_current_active_user, None)
        app.dependency_overrides[get_current_super_admin] = original_admin

    assert client.get(f"{BASE}/technical-properties", headers=super_admin_headers).status_code == 200
    assert client.get(facts, headers=super_admin_headers).status_code == 200
    fact = client.get(f"/api/v1/knowledge/facts/{fact_id}", headers=super_admin_headers).json()
    assert fact["status"] == "asserted"
    assert fact["value"] == "Carbide"
    assert fact["source_id"] == "catalog"
    published = client.get(
        f"/api/v1/knowledge/facts/{published_fact_id}", headers=super_admin_headers
    ).json()
    assert published["value"] == 1
    assert published["status"] == "published"
    assert client.put(
        f"/api/v1/cms/articles/{article_id}", json={"is_published": True},
        headers=super_admin_headers,
    ).status_code == 200
    assert client.get("/api/v1/articles/content-draft").status_code == 200
