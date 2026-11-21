"""Pure local checks for the READ-ONLY home/navigation probe."""
from scripts.home_nav_readonly_probe import flatten_tree, resolve_exact_category, total_count


def test_flatten_tree_preserves_nested_parent_and_child_ids():
    tree = [{"id": 9, "name": "machines", "subcategories": [
        {"id": 121, "name": "sharpener", "slug": "sharpener", "subcategories": []}
    ]}]
    by_id = flatten_tree(tree)
    assert sorted(by_id) == [9, 121]


def test_api_total_count_requires_valid_meta_integer():
    assert total_count({"meta": {"total_count": 17}}) == 17
    assert total_count({"meta": {"total_count": True}}) is None
    assert total_count({"data": []}) is None


def test_explicit_id_never_guesses_a_fallback_by_slug_or_title():
    tree = {9: {"id": 9, "name": "machines", "slug": "machines"}}
    result = resolve_exact_category({"categoryId": 121, "categorySlug": "machines",
                                     "title": "machines"}, tree)
    assert result["status"] == "STALE_ID"
    assert result["category_id"] == 121


def test_legacy_slug_is_only_resolved_when_unique():
    one = {9: {"id": 9, "name": "machines", "slug": "machines"}}
    assert resolve_exact_category({"categoryId": 0, "categorySlug": "machines"}, one)[
        "category_id"
    ] == 9
    two = {**one, 10: {"id": 10, "name": "other", "slug": "machines"}}
    assert resolve_exact_category({"categoryId": 0, "categorySlug": "machines"}, two)[
        "status"
    ] == "AMBIGUOUS_SLUG"
