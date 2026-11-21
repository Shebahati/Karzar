"""Pure checks for issue610 read-only parity tool (no HTTP)."""
from scripts.issue610_nav_parity_readonly import (
    compare,
    commerce_root,
    flatten,
    planned_group_lookup,
    published_root_owners,
    match_old_group_identities,
    load_pr598_supplements,
    REPO,
)


def _tree():
    return [
        {"id": 9, "name": "Machines", "slug": "machines", "parent_id": None,
         "product_count": 9, "subcategories": [
             {"id": 121, "name": "Sharpeners", "slug": "sharpeners",
              "parent_id": 9, "product_count": 5, "subcategories": []},
         ]},
        {"id": 56, "name": "Metrology", "slug": "metrology",
         "parent_id": None, "product_count": 2, "subcategories": []},
    ]


def _plan():
    return {"buyer_group_order": ["KZ.CAT.BUYER_MACHINES"],
            "groups_and_links": [
                {"navigation_key": "KZ.CAT.BUYER_MACHINES", "display_name": "ماشین‌آلات",
                 "parent_navigation_key": "", "kind": "GROUP"},
                {"navigation_key": "KZ.CAT.CAT_121",
                 "parent_navigation_key": "KZ.CAT.BUYER_MACHINES",
                 "kind": "EXISTING_CATEGORY_LINK", "source_category_id": 121},
            ]}


def test_root_resolves_only_actual_live_parents():
    live = flatten(_tree())
    assert commerce_root(121, live) == 9
    assert commerce_root(56, live) == 56
    assert commerce_root(777, live) is None


def test_planned_old_group_is_read_only_identity():
    assert planned_group_lookup(_plan()) == {121: "KZ.CAT.BUYER_MACHINES"}


def test_parity_equivalent_display_label_does_not_fake_a_category_move():
    live = flatten(_tree())
    rows = [{"slug": "machines", "label": "ماشین‌آلات", "root_category_ids": [9]}]
    report = compare(_plan(), live, rows, True, {})
    sharpener = next(row for row in report["diff_rows"] if row["id"] == 121)
    assert sharpener["root_id"] == 9
    assert sharpener["old_group"] == "KZ.CAT.BUYER_MACHINES"
    assert sharpener["new_published_group"] == "machines"
    assert sharpener["group_changed"] is False
    assert report["group_changes"] == 0


def test_unknown_configured_status_is_not_claimed_as_disabled_or_missing():
    live = flatten(_tree())
    report = compare(_plan(), live, [], None, {})
    assert report["configured"] is None
    assert report["group_changes"] == 0


def test_duplicate_and_non_l1_published_memberships_flagged():
    live = flatten(_tree())
    owners, invalid = published_root_owners([
        {"slug": "one", "root_category_ids": [9, 121]},
        {"slug": "two", "root_category_ids": [9, 999]},
    ], live)
    assert owners == {9: "one"}
    assert invalid["invalid_child_ids"] == [{"id": 121, "group": "one"}]
    assert invalid["duplicate_root_assignments"] == [
        {"id": 9, "first": "one", "second": "two"}
    ]
    assert invalid["missing_l1_ids"] == [{"id": 999, "group": "two"}]


def test_current_pr598_source_contains_exactly_19_specs():
    source = REPO / "frontend/Storefront/src/config/buyer-navigation.ts"
    groups, missing = load_pr598_supplements(source, live={})
    assert groups == {}
    assert len(missing) == 19
    assert len({row["code"] for row in missing}) == 19


def test_parity_reports_actual_move_after_confirming_identity_crosswalk():
    live = flatten(_tree())
    rows = [
        {"slug": "machines", "label": "ماشین‌آلات", "root_category_ids": [56]},
        {"slug": "other", "label": "گروه دیگر", "root_category_ids": [9]},
    ]
    report = compare(_plan(), live, rows, True, {})
    sharpener = next(row for row in report["diff_rows"] if row["id"] == 121)
    assert report["confirmed_group_identity_crosswalk"]["KZ.CAT.BUYER_MACHINES"] == "machines"
    assert sharpener["expected_new_group_if_identifiable"] == "machines"
    assert sharpener["new_published_group"] == "other"
    assert sharpener["group_changed"] is True
    assert report["group_changes"] >= 1


def test_renamed_group_is_unmapped_not_automatically_moved():
    live = flatten(_tree())
    rows = [{"slug": "machines", "label": "نام جدید", "root_category_ids": [9]}]
    report = compare(_plan(), live, rows, True, {})
    sharpener = next(row for row in report["diff_rows"] if row["id"] == 121)
    assert sharpener["group_changed"] is None
    assert report["group_changes"] == 0
    assert report["unresolved_link_identity_count"] >= 1
    assert report["unresolved_old_group_identities"]


def test_disabled_root_does_not_reappear_as_singleton_in_parity():
    live = flatten(_tree())
    rows = [{"slug": "machines", "label": "ماشین‌آلات", "root_category_ids": [56]}]
    report = compare(_plan(), live, rows, True, {}, disabled_root_ids=[9])
    sharpener = next(row for row in report["diff_rows"] if row["id"] == 121)
    assert sharpener["disabled_root"] is True
    assert sharpener["new_published_group"] is None
    assert sharpener["group_changed"] is True
