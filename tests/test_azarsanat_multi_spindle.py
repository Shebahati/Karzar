"""M06: prevent automatic recreation of the duplicate multi-spindle category."""

import unittest
from unittest.mock import patch

from scripts import azarsanat_import as importer

ROOT = {"id": 9, "name": "دستگاه‌های صنعتی", "parent_id": None}
BRANCH = {
    "id": 161, "name": "مولتی اسپیندل", "slug": "مولتی-اسپیندل",
    "parent_id": 9, "depth": 2, "is_leaf": False, "is_selectable": False,
}
LEGACY_LEAF = {
    "id": 162, "name": "مولتی اسپیندل", "slug": "مولتی-اسپیندل-2",
    "parent_id": 161, "depth": 3, "is_leaf": True, "is_selectable": True,
}
CONSOLIDATED = {
    **LEGACY_LEAF, "parent_id": 9, "depth": 2, "slug": "مولتی-اسپیندل",
}


class TestMultiSpindleImport(unittest.TestCase):
    def test_existing_legacy_leaf_retained(self):
        self.assertEqual(importer.resolve_multi_spindle_leaf([ROOT, BRANCH, LEGACY_LEAF]), 162)

    def test_consolidated_leaf_retained(self):
        self.assertEqual(importer.resolve_multi_spindle_leaf([ROOT, CONSOLIDATED]), 162)

    def test_no_multi_spindle_category_creation_path(self):
        self.assertFalse(any("مولتی اسپیندل" in path for path in importer.EXTRA_TREES))
        for rows in ([ROOT, BRANCH, LEGACY_LEAF], [ROOT, CONSOLIDATED]):
            with (
                patch.object(importer, "EXTRA_TREES", []),
                patch.object(importer, "http_json", return_value=(200, {"data": rows})) as http,
            ):
                self.assertEqual(importer.ensure_extra_trees({}), {"extra:multi": 162})
                http.assert_called_once_with("GET", f"{importer.API}/categories/", headers={})

    def test_missing_and_drifted_categories_fail_closed(self):
        for rows in (
            [],
            [ROOT],
            [ROOT, BRANCH],
            [ROOT, {**CONSOLIDATED, "is_selectable": False}],
            [ROOT, {**CONSOLIDATED, "slug": "unexpected"}],
            [ROOT, BRANCH, LEGACY_LEAF, {**LEGACY_LEAF, "id": 999}],
            [ROOT, BRANCH, LEGACY_LEAF, {"id": 999, "parent_id": 162}],
        ):
            with self.subTest(rows=rows), self.assertRaises(RuntimeError):
                importer.resolve_multi_spindle_leaf(rows)
        with patch.object(importer, "http_json", return_value=(200, {"data": [ROOT]})) as http:
            with self.assertRaises(RuntimeError):
                importer.ensure_extra_trees({})
            http.assert_called_once_with("GET", f"{importer.API}/categories/", headers={})


if __name__ == "__main__":
    unittest.main()
