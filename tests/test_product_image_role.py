from types import SimpleNamespace

import pytest
from app.schemas.product import ProductImageCreate, ProductImageResponse, ProductImageUploadResponse
from app.utils.product_presenter import _images, get_thumbnail_image_role
from pydantic import ValidationError


def img(id=1, role=None, url="https://api.karzartools.com/static/uploads/products/1/real.webp", primary=True):
    row = SimpleNamespace(id=id, image_url=url, is_primary=primary, display_order=id)
    if role is not None:
        row.image_role = role
    return row


def test_legacy_defaults_and_reviewed_roles():
    assert ProductImageCreate(image_url="/a.jpg").image_role == "legacy_unknown"
    assert ProductImageResponse(id=1, url="/a.jpg", is_primary=True).image_role == "legacy_unknown"
    assert ProductImageUploadResponse(id=1, url="/a.jpg", is_primary=True).image_role == "legacy_unknown"
    for role in ("exact_model", "family_representative"):
        assert ProductImageCreate(image_url="/a.jpg", image_role=role).image_role == role
    for role in ("other", "", None, 123, []):
        with pytest.raises(ValidationError):
            ProductImageCreate(image_url="/a.jpg", image_role=role)


def test_presenter_same_thumbnail_selection_and_legacy():
    representative = img(2, "family_representative", primary=False)
    exact = img(3, "exact_model", url="https://api.karzartools.com/static/uploads/products/1/exact.webp", primary=True)
    placeholder = img(1, "family_representative", url="/images/placeholders/product.svg", primary=True)
    product = SimpleNamespace(images=[representative, placeholder, exact])
    assert get_thumbnail_image_role(product) == "exact_model"
    assert [i.image_role for i in _images(product)] == ["exact_model", "family_representative"]
    assert get_thumbnail_image_role(SimpleNamespace(images=[representative])) == "family_representative"
    assert get_thumbnail_image_role(SimpleNamespace(images=[img()])) == "legacy_unknown"
    assert get_thumbnail_image_role(SimpleNamespace(images=[])) == "legacy_unknown"
    assert _images(SimpleNamespace(images=[img()]))[0].image_role == "legacy_unknown"
