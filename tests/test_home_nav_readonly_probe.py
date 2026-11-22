"""Pure local checks for the READ-ONLY home/navigation probe."""
from scripts import home_nav_readonly_probe as probe
from scripts.home_nav_readonly_probe import (
    declared_image_candidates,
    flatten_tree,
    resolve_exact_category,
    sample_products,
    total_count,
)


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


def test_legacy_metrology_alias_matches_storefront_instead_of_false_negative():
    # Live slugs can differ from marketing's andaze-giri seed.
    tree = {17: {"id": 17, "name": "ابزار اندازه گیری", "slug": "live-measuring"}}
    resolved = resolve_exact_category(
        {"categoryId": 0, "categorySlug": "andaze-giri"}, tree
    )
    assert resolved == {"category_id": 17, "status": "exact_legacy_alias",
                        "category_name": "ابزار اندازه گیری"}


def test_legacy_metrology_alias_is_ambiguous_without_canonical_name():
    tree = {
        17: {"id": 17, "name": "ابزار اندازه‌گیری", "slug": "a"},
        18: {"id": 18, "name": "اندازه گیری دقیق", "slug": "b"},
    }
    resolved = resolve_exact_category(
        {"categoryId": 0, "categorySlug": "andaze-giri"}, tree
    )
    assert resolved["category_id"] is None
    assert resolved["status"] == "AMBIGUOUS_ALIAS"


def test_legacy_canonical_name_wins_over_several_secondary_aliases():
    tree = {
        17: {"id": 17, "name": "اندازه گیری", "slug": "a"},
        18: {"id": 18, "name": "اندازه گیری دقیق", "slug": "b"},
    }
    resolved = resolve_exact_category(
        {"categoryId": 0, "categorySlug": "andaze-giri"}, tree
    )
    assert resolved["status"] == "exact_legacy_name"
    assert resolved["category_id"] == 17


def test_explicit_industrial_id_never_falls_back_to_legacy_title():
    tree = {
        121: {"id": 121, "name": "دستگاه ابزار تیزکن", "slug": "sharpener"},
        12: {"id": 12, "name": "دستگاه‌های صنعتی", "slug": "industrial"},
    }
    resolved = resolve_exact_category(
        {"categoryId": 121, "categorySlug": "dastgah-sanati",
         "title": "دستگاه‌های صنعتی"}, tree
    )
    assert resolved["status"] == "exact_id"
    assert resolved["category_id"] == 121


def test_failed_tree_does_not_report_every_planned_category_missing(monkeypatch):
    def get_json(url, timeout):
        if url.endswith("/categories/tree"):
            return None, "network error"
        if "home-layout" in url:
            return {"sections": []}, None
        return {"meta": {"total_count": 1}}, None

    monkeypatch.setattr(probe, "get_json", get_json)
    report = probe.run("https://shop", "https://api", 1)
    assert report["navigation"]["error"] == "network error"
    assert "missing_planned_ids" not in report["navigation"]


def test_malformed_count_is_an_error(monkeypatch):
    monkeypatch.setattr(probe, "get_json", lambda *args: ({"data": []}, None))
    assert probe.product_count_query("https://api", 1)["error"] == "invalid_total_count"


def test_declared_image_candidates_exclude_known_placeholders_and_dedupe():
    assert declared_image_candidates({"thumbnail": "/images/placeholders/karzar-editorial.svg"}) == []
    assert declared_image_candidates({"thumbnail": "/images/no_image.png"}) == []
    url = "https://api.karzartools.com/static/uploads/products/99/a.jpg"
    assert declared_image_candidates({
        "thumbnail": url,
        "images": [{"url": url, "is_primary": True}],
    }) == [url]


def test_sample_products_never_claims_renderability_without_storefront_runtime(monkeypatch):
    from scripts import home_nav_readonly_probe as probe
    image = "https://api.karzartools.com/static/uploads/products/99/a.jpg"
    def stub_get_json(_url, _timeout):
        return {"data": [
            {"id": 1, "sku": "IMG-1", "thumbnail": image},
            {"id": 2, "sku": "IMG-2", "thumbnail": "/images/placeholders/default-product.jpg"},
        ]}, None
    monkeypatch.setattr(probe, "get_json", stub_get_json)
    report = sample_products("https://api.example.invalid/api/v1", 1, on_sale="true")
    assert report["error"] is None
    assert report["sample_size"] == 2
    assert report["with_image_url_candidates"] == 1
    assert report["renderable_card_count"] is None
