"""Unit tests for category depth and product-category validation rules."""

import pytest
from app.db.models.product import Category
from app.utils.category_depth import build_category_metadata, is_selectable_product_category


def _category(category_id: int, name: str, parent_id: int | None = None) -> Category:
    slug = name.lower().replace(" ", "-")
    return Category(id=category_id, name=name, parent_id=parent_id, slug=slug)


class TestSelectableCategoryRules:
    def test_root_leaf_is_not_selectable(self):
        categories = [_category(1, "Root")]
        meta = build_category_metadata(categories)[1]
        assert meta["is_leaf"] is True
        assert is_selectable_product_category(meta) is False

    def test_depth_two_leaf_is_selectable(self):
        categories = [
            _category(1, "Root"),
            _category(2, "Leaf", 1),
        ]
        meta = build_category_metadata(categories)[2]
        assert meta["depth"] == 2
        assert is_selectable_product_category(meta) is True

    def test_depth_three_leaf_is_selectable(self):
        categories = [
            _category(1, "Root"),
            _category(2, "Branch", 1),
            _category(3, "Leaf", 2),
        ]
        meta = build_category_metadata(categories)[3]
        assert is_selectable_product_category(meta) is True

    def test_non_leaf_intermediate_is_not_selectable(self):
        categories = [
            _category(1, "Root"),
            _category(2, "Branch", 1),
            _category(3, "Leaf", 2),
        ]
        meta = build_category_metadata(categories)[2]
        assert meta["is_leaf"] is False
        assert is_selectable_product_category(meta) is False


@pytest.mark.usefixtures("override_database")
class TestProductCategoryValidationEndpoint:
    def test_create_product_rejects_root_category(self, valid_product_data, super_admin_headers):
        from app.main import app
        from fastapi.testclient import TestClient

        client = TestClient(app)
        valid_product_data["category_id"] = 1
        response = client.post(
            "/api/v1/products/",
            json=valid_product_data,
            headers=super_admin_headers,
        )
        assert response.status_code == 400
        body = response.json()
        assert body["error_code"] == "BAD_REQUEST"
        assert body["details"][0]["field"] == "category_id"

    def test_create_product_rejects_uncategorized(self, valid_product_data, super_admin_headers):
        from app.main import app
        from fastapi.testclient import TestClient

        client = TestClient(app)
        payload = {**valid_product_data, "sku": "NO-CAT-001"}
        payload["category_id"] = None
        response = client.post(
            "/api/v1/products/",
            json=payload,
            headers=super_admin_headers,
        )
        assert response.status_code == 422

    def test_list_products_filters_category_subtree(
        self, valid_product_data, super_admin_headers
    ):
        from app.main import app
        from fastapi.testclient import TestClient

        client = TestClient(app)
        valid_product_data["sku"] = "SUBTREE-001"
        valid_product_data["category_id"] = 3
        create = client.post(
            "/api/v1/products/",
            json=valid_product_data,
            headers=super_admin_headers,
        )
        assert create.status_code == 201
        product_id = create.json()["id"]
        image = client.post(
            f"/api/v1/products/{product_id}/images",
            json={"image_url": "https://cdn.example.com/subtree-test.jpg", "is_primary": True},
            headers=super_admin_headers,
        )
        assert image.status_code == 201, image.text

        by_leaf = client.get("/api/v1/products/?category_id=3")
        assert by_leaf.status_code == 200
        assert by_leaf.json()["meta"]["total_count"] == 1

        by_root = client.get("/api/v1/products/?category_id=1")
        assert by_root.status_code == 200
        assert by_root.json()["meta"]["total_count"] == 1

        by_branch = client.get("/api/v1/products/?category_id=2")
        assert by_branch.status_code == 200
        assert by_branch.json()["meta"]["total_count"] == 1


def test_ancestor_ids_contract():
    categories = [
        _category(1, "Root"),
        _category(2, "Branch", 1),
        _category(3, "Leaf", 2),
        _category(4, "Sibling", 1),
    ]

    meta = build_category_metadata(categories)

    expected = {
        1: [],
        2: [1],
        3: [1, 2],
        4: [1],
    }

    for cid, ancestors in expected.items():
        assert meta[cid]["ancestor_ids"] == ancestors
        assert cid not in meta[cid]["ancestor_ids"]

    assert meta[3]["breadcrumb"] == [
        "Root", "Branch", "Leaf"
    ]



def test_category_api_ancestor_contract(override_database):
    from app.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)

    response = client.get("/api/v1/categories/")
    assert response.status_code == 200

    rows = response.json()["data"]
    by_id = {row["id"]: row for row in rows}

    expected = {
        1: [],
        2: [1],
        3: [1, 2],
    }

    for cid, ancestors in expected.items():
        row = by_id[cid]
        assert row["ancestor_ids"] == ancestors
        assert row["depth"] == len(ancestors) + 1

        expected_names = [
            by_id[x]["name"] for x in ancestors + [cid]
        ]

        assert row["breadcrumb"] == expected_names

        detail = client.get(
            f"/api/v1/categories/slug/{row['slug']}"
        )

        assert detail.status_code == 200
        assert detail.json()["ancestor_ids"] == ancestors


def test_product_api_ancestor_contract(
    valid_product_data, super_admin_headers
):
    from app.main import app
    from fastapi.testclient import TestClient

    client = TestClient(app)

    payload = {
        **valid_product_data,
        "sku": "ANCESTOR-REGRESSION-001",
        "category_id": 3,
    }

    created = client.post(
        "/api/v1/products/",
        json=payload,
        headers=super_admin_headers,
    )

    assert created.status_code == 201, created.text

    pid = created.json()["id"]

    image = client.post(
        f"/api/v1/products/{pid}/images",
        json={
            "image_url": "https://cdn.example.com/ancestor-test.jpg",
            "is_primary": True,
        },
        headers=super_admin_headers,
    )

    assert image.status_code == 201, image.text

    response = client.get(f"/api/v1/products/{pid}")

    assert response.status_code == 200

    category = response.json()["category"]

    assert category["id"] == 3
    assert category["ancestor_ids"] == [1, 2]

    assert category["breadcrumb"] == [
        "Digital Calipers",
        "Standard Type",
        "0-150mm Range",
    ]
