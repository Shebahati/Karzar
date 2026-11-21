"""Pure API response contract: distinguish no publication from deliberate disable."""
from app.schemas.storefront import NavGroupPublicListResponse


def test_public_nav_groups_distinguish_empty_config_from_all_disabled():
    unconfigured = NavGroupPublicListResponse.model_validate(
        {"data": [], "configured": False}
    )
    all_disabled = NavGroupPublicListResponse.model_validate(
        {"data": [], "configured": True}
    )
    assert unconfigured.data == all_disabled.data == []
    assert unconfigured.configured is False
    assert all_disabled.configured is True
    assert all_disabled.disabled_root_category_ids == []


def test_public_nav_groups_preserve_canonical_l1_ids():
    response = NavGroupPublicListResponse.model_validate({
        "configured": True,
        "data": [{"id": 4, "slug": "machines", "label": "ماشین‌آلات",
                  "sort_order": 3, "highlight": False, "root_category_ids": [9]}],
    })
    assert response.data[0].root_category_ids == [9]
    assert response.data[0].slug == "machines"
