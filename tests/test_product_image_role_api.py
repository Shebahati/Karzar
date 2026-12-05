from io import BytesIO

from app.api.deps import get_current_super_admin
from app.main import app
from app.utils import file_storage
from fastapi.testclient import TestClient
from PIL import Image

client = TestClient(app)


def test_image_role_api_roundtrip(
    super_admin_headers,
    valid_product_data,
    monkeypatch,
    tmp_path,
):
    monkeypatch.setattr(file_storage, "UPLOAD_ROOT", tmp_path)
    monkeypatch.delitem(
        app.dependency_overrides,
        get_current_super_admin,
        raising=True,
    )

    data = {
        **valid_product_data,
        "sku": "ROLE-API-001",
        "name": "Image role test product",
        "is_active": True,
        "is_available": True,
    }

    created = client.post(
        "/api/v1/products/",
        json=data,
        headers=super_admin_headers,
    )
    assert created.status_code == 201, created.text

    pid = created.json()["id"]
    endpoint = f"/api/v1/products/{pid}/images"

    def add_image(body):
        response = client.post(
            endpoint,
            headers=super_admin_headers,
            json=body,
        )
        assert response.status_code == 201, response.text
        return response.json()

    def detail():
        response = client.get(
            f"/api/v1/products/{pid}"
        )
        assert response.status_code == 200, response.text
        return response.json()

    def summary():
        response = client.get(
            "/api/v1/products/",
            params={"ids": str(pid)},
        )
        assert response.status_code == 200, response.text
        return next(
            item for item in response.json()["data"]
            if item["id"] == pid
        )

    legacy_url = "https://8.8.8.8/test/legacy.webp"
    family_url = "https://8.8.8.8/test/family.webp"

    add_image({
        "image_url": legacy_url,
    })

    first = detail()
    assert first["images"][0]["image_role"] == "legacy_unknown"
    assert first["thumbnail_image_role"] == "legacy_unknown"

    add_image({
        "image_url": family_url,
        "image_role": "family_representative",
        "is_primary": True,
    })

    family = detail()
    assert family["thumbnail"] == family_url
    assert family["thumbnail_image_role"] == "family_representative"
    assert summary()["thumbnail_image_role"] == "family_representative"

    legacy = next(
        item for item in family["images"]
        if item["url"] == legacy_url
    )
    assert legacy["image_role"] == "legacy_unknown"

    family_image = next(
        item for item in family["images"]
        if item["url"] == family_url
    )
    assert family_image["image_role"] == "family_representative"

    payload = BytesIO()
    Image.new("RGB", (64, 64), "white").save(
        payload, format="PNG"
    )

    upload = client.post(
        endpoint,
        headers=super_admin_headers,
        files={
            "file": (
                "sample.png",
                payload.getvalue(),
                "image/png",
            )
        },
        data={"image_role": "exact_model"},
    )
    assert upload.status_code == 201, upload.text

    uploaded = upload.json()
    assert uploaded["image_role"] == "exact_model"

    files = list(tmp_path.rglob("*.png"))
    assert len(files) == 1
    assert files[0].read_bytes() == payload.getvalue()

    images_before = detail()["images"]

    for invalid in ["invalid", "", None, 123, []]:
        bad = client.post(
            endpoint,
            headers=super_admin_headers,
            json={
                "image_url": family_url,
                "image_role": invalid,
            },
        )
        assert bad.status_code == 400, bad.text

    bad_upload = client.post(
        endpoint,
        headers=super_admin_headers,
        files={
            "file": (
                "invalid.png",
                payload.getvalue(),
                "image/png",
            )
        },
        data={"image_role": "invalid_role"},
    )
    assert bad_upload.status_code == 400, bad_upload.text

    assert detail()["images"] == images_before
    assert len(list(tmp_path.rglob("*.png"))) == 1

    unauthorized = client.post(
        endpoint,
        json={
            "image_url": family_url,
            "image_role": "family_representative",
        },
    )
    assert unauthorized.status_code in (401, 403)
    assert detail()["images"] == images_before

    primary = client.patch(
        f"{endpoint}/{uploaded['id']}/primary",
        headers=super_admin_headers,
    )
    assert primary.status_code == 200, primary.text

    final = detail()
    assert final["thumbnail_image_role"] == "exact_model"
    assert summary()["thumbnail_image_role"] == "exact_model"

    roles = {
        item["id"]: item["image_role"]
        for item in final["images"]
    }

    assert roles[legacy["id"]] == "legacy_unknown"
    assert roles[family_image["id"]] == "family_representative"
    assert roles[uploaded["id"]] == "exact_model"
    assert len(roles) == 3

    order = [
        uploaded["id"],
        family_image["id"],
        legacy["id"],
    ]

    reordered = client.patch(
        f"{endpoint}/reorder",
        headers=super_admin_headers,
        json={"image_ids": order},
    )
    assert reordered.status_code == 200, reordered.text

    assert {
        item["id"]: item["image_role"]
        for item in detail()["images"]
    } == roles
