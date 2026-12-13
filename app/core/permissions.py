"""Explicit staff permissions; the catalog role is provisioned in later RBAC phases."""

from enum import StrEnum
from types import MappingProxyType


class Permission(StrEnum):
    CATALOG_READ = "catalog.read"
    CATALOG_CONTENT_UPDATE = "catalog.content.update"
    CATALOG_IMAGES_MANAGE = "catalog.images.manage"
    CATALOG_STATS_READ = "catalog.stats.read"
    CATALOG_PUBLIC_PRICE_READ = "catalog.public_price.read"
    CATEGORY_READ = "category.read"
    CATEGORY_METADATA_UPDATE = "category.metadata.update"
    CMS_READ = "cms.read"
    CMS_DRAFT_UPDATE = "cms.draft.update"
    KNOWLEDGE_READ = "knowledge.read"
    KNOWLEDGE_DRAFT_UPDATE = "knowledge.draft.update"
    # Separate privileged capabilities; never included in the catalog role.
    PRODUCTS_CREATE = "products.create"
    PRODUCTS_DELETE = "products.delete"
    PRODUCTS_RESTORE = "products.restore"
    PRODUCTS_PRICE_UPDATE = "products.price.update"
    PRODUCTS_AVAILABILITY_UPDATE = "products.availability.update"
    PRODUCTS_STOCK_UPDATE = "products.stock.update"
    PRODUCTS_LIFECYCLE_UPDATE = "products.lifecycle.update"
    CATEGORY_DELETE = "category.delete"
    CMS_PUBLISH = "cms.publish"
    KNOWLEDGE_PUBLISH = "knowledge.publish"
    ORDERS_READ = "orders.read"
    ORDERS_MANAGE = "orders.manage"
    FINANCE_READ = "finance.read"
    FINANCE_MANAGE = "finance.manage"
    CUSTOMERS_MANAGE = "customers.manage"
    USERS_MANAGE = "users.manage"
    AUDIT_READ = "audit.read"
    SETTINGS_MANAGE = "settings.manage"


CATALOG_MANAGER_PERMISSIONS = frozenset(
    {
        Permission.CATALOG_READ,
        Permission.CATALOG_CONTENT_UPDATE,
        Permission.CATALOG_IMAGES_MANAGE,
        Permission.CATALOG_STATS_READ,
        Permission.CATALOG_PUBLIC_PRICE_READ,
        Permission.CATEGORY_READ,
        Permission.CATEGORY_METADATA_UPDATE,
        Permission.CMS_READ,
        Permission.CMS_DRAFT_UPDATE,
        Permission.KNOWLEDGE_READ,
        Permission.KNOWLEDGE_DRAFT_UPDATE,
    }
)

# UserRole inherits str; it is safe to pass the database-resolved enum directly.
# No wildcard: unknown permissions and unknown roles always fail closed.
ROLE_PERMISSIONS = MappingProxyType(
    {
        "super_admin": frozenset(Permission),
        "catalog_manager": CATALOG_MANAGER_PERMISSIONS,
        "b2b_customer": frozenset(),
        "b2c_customer": frozenset(),
    }
)

# RBAC-02: reserve the new role and its intended grants, but explicitly keep it
# dormant until backend isolation, provisioning and frontend checks are complete.
_ENABLED_ROLES = frozenset({"super_admin", "b2b_customer", "b2c_customer"})


def is_role_enabled(role: str) -> bool:
    """Return whether this known role may authenticate in the current phase."""
    return isinstance(role, str) and role in _ENABLED_ROLES


def has_permission(role: str, permission: Permission | str) -> bool:
    """Evaluate an enabled role and a known staff permission (deny by default)."""
    if not is_role_enabled(role):
        return False
    try:
        requested = Permission(permission)
    except (TypeError, ValueError):
        return False
    return requested in ROLE_PERMISSIONS.get(role, frozenset())
