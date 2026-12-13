"""Seed only a fresh, disposable GitHub-hosted CI database for the browser rehearsal."""

import asyncio
import os
from decimal import Decimal

from sqlalchemy import func, select, text

from app.core.config import settings
from app.core.security import get_password_hash
from app.db.database import async_session_maker, engine
from app.db.models import Brand, Category, Product, User, UserRole


async def main() -> None:
    if (
        os.getenv("GITHUB_ACTIONS") != "true"
        or os.getenv("RUNNER_ENVIRONMENT") != "github-hosted"
        or settings.POSTGRES_SERVER != "127.0.0.1"
        or settings.POSTGRES_DB != "karzar_ci"
        or settings.KARZAR_DATA_PLANE != "development"
        or settings.APP_ENV != "development"
        or not settings.CATALOG_MANAGER_ENABLED
    ):
        raise RuntimeError("Refusing to seed outside isolated RBAC rehearsal")

    try:
        async with async_session_maker() as db:
            if await db.scalar(text("SELECT current_database()")) != "karzar_ci":
                raise RuntimeError("Unexpected database")
            if await db.scalar(select(func.count(User.id))):
                raise RuntimeError("Refusing to seed a database containing users")

            root = Category(name="RBAC CI root", slug="rbac-ci-root")
            brand = Brand(name="RBAC CI brand", slug="rbac-ci-brand")
            db.add_all([root, brand])
            await db.flush()
            category = Category(name="RBAC CI leaf", slug="rbac-ci-leaf", parent_id=root.id)
            db.add(category)
            await db.flush()
            db.add_all([
                User(
                    phone_number="09127773495",
                    hashed_password=get_password_hash("CI-only-admin-password-123!"),
                    full_name="CI Admin",
                    role=UserRole.SUPER_ADMIN,
                    is_active=True,
                ),
                Product(
                    name="RBAC CI test product",
                    sku="RBAC-CI-PRODUCT",
                    slug="rbac-ci-test-product",
                    category_id=category.id,
                    brand_id=brand.id,
                    base_price=Decimal("125000"),
                    original_price=Decimal("150000"),
                    stock_quantity=Decimal("3"),
                    is_active=True,
                    description="Original synthetic description",
                ),
            ])
            await db.commit()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
