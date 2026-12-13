"""RBAC-02 policy contract; usable without a database or FastAPI app."""

import unittest
from enum import Enum
from unittest.mock import patch

from app.core.permissions import (
    CATALOG_MANAGER_PERMISSIONS,
    ROLE_PERMISSIONS,
    Permission,
    has_permission,
    is_role_enabled,
)


class PermissionPolicyTests(unittest.TestCase):
    def test_existing_roles_and_super_admin_permissions(self):
        for role in ("super_admin", "b2b_customer", "b2c_customer"):
            self.assertTrue(is_role_enabled(role))
        for permission in Permission:
            self.assertTrue(has_permission("super_admin", permission))
            self.assertFalse(has_permission("b2b_customer", permission))
            self.assertFalse(has_permission("b2c_customer", permission))

    def test_catalog_grants_are_explicit_and_dormant(self):
        self.assertEqual(
            {permission.value for permission in CATALOG_MANAGER_PERMISSIONS},
            {
                "catalog.read",
                "catalog.content.update",
                "catalog.images.manage",
                "catalog.stats.read",
                "catalog.public_price.read",
                "cms.read",
                "cms.draft.update",
            },
        )
        self.assertFalse(is_role_enabled("catalog_manager"))
        for permission in Permission:
            self.assertFalse(has_permission("catalog_manager", permission))

    def test_prospective_enabled_catalog_role_denies_category_and_knowledge(self):
        with patch("app.core.permissions.settings.CATALOG_MANAGER_ENABLED", True):
            for permission in (
                Permission.CATEGORY_READ,
                Permission.CATEGORY_METADATA_UPDATE,
                Permission.KNOWLEDGE_READ,
                Permission.KNOWLEDGE_DRAFT_UPDATE,
                Permission.FINANCE_READ,
                Permission.ORDERS_READ,
                Permission.CMS_PUBLISH,
            ):
                self.assertFalse(has_permission("catalog_manager", permission))
                self.assertTrue(has_permission("super_admin", permission))
            for permission in CATALOG_MANAGER_PERMISSIONS:
                self.assertTrue(has_permission("catalog_manager", permission))

    def test_rollout_does_not_change_other_roles_and_checks_every_grant(self):
        for enabled in (False, True):
            with patch("app.core.permissions.settings.CATALOG_MANAGER_ENABLED", enabled):
                self.assertEqual(is_role_enabled("catalog_manager"), enabled)
                for role in ("super_admin", "b2b_customer", "b2c_customer"):
                    self.assertTrue(is_role_enabled(role))
                for permission in Permission:
                    self.assertEqual(
                        has_permission("catalog_manager", permission),
                        enabled and permission in CATALOG_MANAGER_PERMISSIONS,
                    )

    def test_unknown_roles_permissions_and_wildcards_are_denied(self):
        for role in ("", "unknown", "SUPER_ADMIN", "super_admin ", None, []):
            self.assertFalse(is_role_enabled(role))
            self.assertFalse(has_permission(role, Permission.CATALOG_READ))
        for permission in ("", "unknown", "*", "catalog.*", None, []):
            self.assertFalse(has_permission("super_admin", permission))

    def test_str_enum_role_and_read_only_grants(self):
        class Role(str, Enum):
            SUPER_ADMIN = "super_admin"

        self.assertTrue(has_permission(Role.SUPER_ADMIN, "catalog.read"))
        with self.assertRaises(TypeError):
            ROLE_PERMISSIONS["catalog_manager"] = frozenset(Permission)
        with self.assertRaises(AttributeError):
            CATALOG_MANAGER_PERMISSIONS.add(Permission.FINANCE_READ)


if __name__ == "__main__":
    unittest.main()
