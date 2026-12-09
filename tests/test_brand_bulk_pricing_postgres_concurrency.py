"""Brand bulk pricing apply — PostgreSQL concurrency on disposable databases only."""

from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.core.config import settings
from app.core.security import get_password_hash
from app.db.models import Base  # noqa: F401 — register ORM mappers
from app.db.models.product import (
    Brand,
    Category,
    Product,
    StockUnitEnum,
    get_default_specifications,
)
from app.db.models.user import User, UserRole
from app.schemas.brand_bulk_pricing import (
    BrandBulkPricingAdjustRequest,
    BrandBulkPricingConfirmRequest,
)
from app.services.brand_bulk_pricing_service import BrandBulkPricingService
from app.utils.storefront_catalog import decimal_to_api_string
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from tests.bbp_apply_race_harness import (
    ApplyRaceCoordinator,
    install_apply_cohort_snapshot_hook,
    run_apply_with_race,
)
from tests.brand_bulk_pricing_disposable_db import (
    assert_disposable_database_name,
    disposable_bbp_database,
    seal_bbp_template_database,
)

REPO_ROOT = Path(__file__).resolve().parents[1]

_REQUIRED_PG_ENV = (
    "POSTGRES_SERVER",
    "POSTGRES_PORT",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "POSTGRES_DB",
)
for _var in _REQUIRED_PG_ENV:
    if not os.environ.get(_var):
        raise RuntimeError(
            f"Missing {_var}; brand bulk pricing concurrency tests require POSTGRES_* env vars",
        )

RUN_BBP_PG_CONCURRENCY = os.environ.get("KARZAR_RUN_BBP_PG_CONCURRENCY") == "1"
os.environ.setdefault("KARZAR_BBP_DISPOSABLE_PG_ALLOWED", "1")

pytestmark = [
    pytest.mark.skipif(
        not RUN_BBP_PG_CONCURRENCY,
        reason="set KARZAR_RUN_BBP_PG_CONCURRENCY=1 to run disposable PostgreSQL concurrency tests",
    ),
]


def _alembic_env(db_name: str) -> dict[str, str]:
    assert_disposable_database_name(db_name)
    env = os.environ.copy()
    env["POSTGRES_DB"] = db_name
    env.setdefault("APP_ENV", "development")
    env.setdefault("KARZAR_DATA_PLANE", "development")
    env.setdefault("SECRET_KEY", "test-secret-key-with-at-least-32-characters")
    env.setdefault("KARZAR_BBP_DISPOSABLE_PG_ALLOWED", "1")
    return env


def _run_alembic(db_name: str, *args: str) -> None:
    subprocess.run(
        ["alembic", *args],
        cwd=REPO_ROOT,
        env=_alembic_env(db_name),
        check=True,
        capture_output=True,
        text=True,
    )


def _async_url(db_name: str) -> str:
    assert_disposable_database_name(db_name)
    return (
        f"postgresql+asyncpg://{os.environ['POSTGRES_USER']}:"
        f"{os.environ['POSTGRES_PASSWORD']}@{os.environ['POSTGRES_SERVER']}:"
        f"{os.environ['POSTGRES_PORT']}/{db_name}"
    )


def _session_maker(db_name: str) -> tuple[Any, async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(_async_url(db_name), poolclass=NullPool)
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    return engine, maker


async def confirm_operation(
    db: AsyncSession,
    *,
    brand_id: int,
    actor: User,
    amount: str = "10",
    direction: str = "increase",
) -> int:
    adjust = BrandBulkPricingAdjustRequest(
        brand_id=brand_id,
        mode="percent",
        direction=direction,
        amount=Decimal(amount),
    )
    preview = await BrandBulkPricingService.preview(db, adjust)
    confirm_payload = BrandBulkPricingConfirmRequest(
        brand_id=brand_id,
        mode="percent",
        direction=direction,
        amount=Decimal(amount),
        manifest_sha256=preview.manifest_sha256,
    )
    detail = await BrandBulkPricingService.confirm(db, confirm_payload, actor=actor)
    return detail.id


async def apply_operation(
    db: AsyncSession,
    operation_id: int,
    *,
    actor: User,
    idempotency_key: str | None,
):
    return await BrandBulkPricingService.apply_operation(
        db,
        operation_id,
        actor=actor,
        idempotency_key=idempotency_key,
    )


class SeedContext:
    __slots__ = ("admin_id", "brand_id", "category_id", "product_ids")

    def __init__(
        self,
        *,
        admin_id: int,
        brand_id: int,
        category_id: int,
        product_ids: list[int],
    ) -> None:
        self.admin_id = admin_id
        self.brand_id = brand_id
        self.category_id = category_id
        self.product_ids = product_ids


async def _seed_catalog(
    session: AsyncSession,
    *,
    product_specs: list[tuple[str, str, str | None]],
    extra_brand: bool = False,
) -> SeedContext:
    root = Category(
        name=f"BBP Root {uuid.uuid4().hex[:8]}", slug=f"bbp-root-{uuid.uuid4().hex[:8]}"
    )
    session.add(root)
    await session.flush()
    mid = Category(
        name=f"BBP Mid {uuid.uuid4().hex[:8]}",
        parent_id=root.id,
        slug=f"bbp-mid-{uuid.uuid4().hex[:8]}",
    )
    session.add(mid)
    await session.flush()
    leaf = Category(
        name=f"BBP Leaf {uuid.uuid4().hex[:8]}",
        parent_id=mid.id,
        slug=f"bbp-leaf-{uuid.uuid4().hex[:8]}",
    )
    brand = Brand(
        name=f"BBP Brand {uuid.uuid4().hex[:8]}",
        slug=f"bbp-brand-{uuid.uuid4().hex[:8]}",
        country="IR",
    )
    session.add_all([leaf, brand])
    await session.flush()
    if extra_brand:
        other = Brand(
            name=f"BBP Other {uuid.uuid4().hex[:8]}",
            slug=f"bbp-other-{uuid.uuid4().hex[:8]}",
            country="IR",
        )
        session.add(other)
        await session.flush()

    admin = User(
        phone_number=f"09{uuid.uuid4().int % 10_000_000_000:010d}"[-11:],
        hashed_password=get_password_hash("adminpass123"),
        full_name="BBP Concurrency Admin",
        role=UserRole.SUPER_ADMIN,
        is_active=True,
    )
    session.add(admin)
    await session.flush()

    product_ids: list[int] = []
    for sku, base_price, original_price in product_specs:
        suffix = uuid.uuid4().hex[:6]
        product = Product(
            sku=f"{sku}-{suffix}",
            slug=f"{sku.lower()}-{suffix}",
            name=f"Product {sku}",
            category_id=leaf.id,
            brand_id=brand.id,
            base_price=Decimal(base_price),
            original_price=Decimal(original_price) if original_price else None,
            is_available=True,
            is_active=True,
            stock_unit=StockUnitEnum.PIECE,
            specifications=get_default_specifications(),
        )
        session.add(product)
        await session.flush()
        product_ids.append(product.id)

    await session.commit()
    return SeedContext(
        admin_id=admin.id,
        brand_id=brand.id,
        category_id=leaf.id,
        product_ids=product_ids,
    )


async def _load_actor(session: AsyncSession, admin_id: int) -> User:
    actor = await session.get(User, admin_id)
    assert actor is not None
    return actor


async def _product_prices(
    session: AsyncSession, product_ids: list[int]
) -> dict[int, tuple[str | None, str | None]]:
    rows = (
        (await session.execute(select(Product).where(Product.id.in_(product_ids)))).scalars().all()
    )
    return {
        p.id: (
            decimal_to_api_string(p.base_price),
            decimal_to_api_string(p.original_price),
        )
        for p in rows
    }


async def _apply_expect_conflict_during_race(
    maker: async_sessionmaker[AsyncSession],
    ctx: SeedContext,
    operation_id: int,
    idempotency_key: str,
    monkeypatch: pytest.MonkeyPatch,
    competitor,
) -> tuple[HTTPException | None, Any]:
    install_apply_cohort_snapshot_hook(monkeypatch)

    async def _apply_coro() -> HTTPException | None:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            try:
                await apply_operation(
                    session,
                    operation_id,
                    actor=actor,
                    idempotency_key=idempotency_key,
                )
            except HTTPException as exc:
                return exc
        return None

    drift_exc, coord = await run_apply_with_race(_apply_coro(), competitor)
    assert coord.snapshot_reached.is_set()
    assert coord.competitor_committed_after_snapshot
    return drift_exc, coord


@pytest.fixture
def bbp_apply_enabled(monkeypatch):
    monkeypatch.setattr(settings, "BRAND_BULK_PRICE_APPLY_ENABLED", True)


@pytest.fixture(scope="module")
def migrated_bbp_template():
    with disposable_bbp_database() as template_db:
        _run_alembic(template_db, "upgrade", "head")
        asyncio.run(seal_bbp_template_database(template_db))
        yield template_db


@pytest.fixture
def disposable_bbp_db(bbp_apply_enabled, migrated_bbp_template):
    with disposable_bbp_database(template_db=migrated_bbp_template) as db_name:
        assert_disposable_database_name(db_name)
        yield db_name


async def _prepare_db(
    db_name: str,
    *,
    product_specs: list[tuple[str, str, str | None]],
    extra_brand: bool = False,
) -> tuple[Any, async_sessionmaker[AsyncSession], SeedContext]:
    engine, maker = _session_maker(db_name)
    async with maker() as session:
        ctx = await _seed_catalog(session, product_specs=product_specs, extra_brand=extra_brand)
    return engine, maker, ctx


def test_concurrent_apply_same_operation_same_idem_key(disposable_bbp_db: str):
    asyncio.run(_async_test_concurrent_apply_same_operation_same_idem_key(disposable_bbp_db))


async def _async_test_concurrent_apply_same_operation_same_idem_key(disposable_bbp_db: str) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-A", "100", None), ("BBP-B", "200", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async def _apply_once() -> Any:
            async with maker() as session:
                actor = await _load_actor(session, ctx.admin_id)
                return await apply_operation(
                    session,
                    operation_id,
                    actor=actor,
                    idempotency_key="bbp-conc-same-idem",
                )

        first, second = await asyncio.gather(_apply_once(), _apply_once())
        assert first.model_dump() == second.model_dump()
        assert first.status == "applied"
        assert first.applied_count == 2

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("110.00"))
        assert prices[ctx.product_ids[1]][0] == decimal_to_api_string(Decimal("220.00"))
    finally:
        await engine.dispose()


def test_concurrent_apply_same_operation_different_idem_keys(disposable_bbp_db: str):
    asyncio.run(_async_test_concurrent_apply_same_operation_different_idem_keys(disposable_bbp_db))


async def _async_test_concurrent_apply_same_operation_different_idem_keys(
    disposable_bbp_db: str,
) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-IDEM", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async def _apply(key: str) -> tuple[str, Any]:
            async with maker() as session:
                actor = await _load_actor(session, ctx.admin_id)
                try:
                    body = await apply_operation(
                        session,
                        operation_id,
                        actor=actor,
                        idempotency_key=key,
                    )
                    return "ok", body
                except HTTPException as exc:
                    return "http", exc

        left, right = await asyncio.gather(_apply("key-a"), _apply("key-b"))
        outcomes = {left[0], right[0]}
        assert outcomes <= {"ok", "http"}

        ok_bodies = [item[1] for item in (left, right) if item[0] == "ok"]
        assert len(ok_bodies) >= 1
        for body in ok_bodies:
            assert body.status == "applied"
            assert body.applied_count == 1

        http_errors = [item[1] for item in (left, right) if item[0] == "http"]
        for err in http_errors:
            assert err.status_code == 409

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("110.00"))
    finally:
        await engine.dispose()


def test_concurrent_apply_two_confirmed_operations_same_brand(disposable_bbp_db: str):
    asyncio.run(_async_test_concurrent_apply_two_confirmed_operations_same_brand(disposable_bbp_db))


async def _async_test_concurrent_apply_two_confirmed_operations_same_brand(
    disposable_bbp_db: str,
) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-LOCK", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            op1 = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor, amount="10")
            op2 = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor, amount="5")

        async def _apply(op_id: int, key: str) -> Any:
            async with maker() as session:
                actor = await _load_actor(session, ctx.admin_id)
                return await apply_operation(session, op_id, actor=actor, idempotency_key=key)

        r1, r2 = await asyncio.gather(
            _apply(op1, "op1"),
            _apply(op2, "op2"),
            return_exceptions=True,
        )
        outcomes = [r for r in (r1, r2) if not isinstance(r, BaseException)]
        conflicts = [r for r in (r1, r2) if isinstance(r, HTTPException) and r.status_code == 409]
        assert len(outcomes) == 1
        assert outcomes[0].status == "applied"
        assert len(conflicts) == 1

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        final = prices[ctx.product_ids[0]][0]
        assert final in (
            decimal_to_api_string(Decimal("110.00")),
            decimal_to_api_string(Decimal("105.00")),
        )
    finally:
        await engine.dispose()


def test_concurrent_base_price_update_during_apply_is_drift(disposable_bbp_db: str, monkeypatch):
    asyncio.run(
        _async_test_concurrent_base_price_update_during_apply_is_drift(
            disposable_bbp_db, monkeypatch
        )
    )


async def _async_test_concurrent_base_price_update_during_apply_is_drift(
    disposable_bbp_db: str, monkeypatch
) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-DRIFT-BP", "100", None), ("BBP-DRIFT-BP2", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async def _competitor(_coord) -> None:
            async with maker() as session:
                product = await session.get(Product, ctx.product_ids[0])
                assert product is not None
                product.base_price = Decimal("999")
                await session.commit()

        drift_exc, coord = await _apply_expect_conflict_during_race(
            maker,
            ctx,
            operation_id,
            "drift-base",
            monkeypatch,
            _competitor,
        )
        assert coord.snapshot_product_count == 2
        assert drift_exc is not None
        assert drift_exc.status_code == 409

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("999.00"))
        assert prices[ctx.product_ids[1]][0] == decimal_to_api_string(Decimal("100.00"))
    finally:
        await engine.dispose()


def test_concurrent_product_insert_during_apply_fingerprint_drift(
    disposable_bbp_db: str, monkeypatch
):
    """Legacy matrix entry — delegates to post-confirm fingerprint drift (Test A)."""
    asyncio.run(_async_test_post_confirm_product_insert_fingerprint_drift_409(disposable_bbp_db))


def test_post_confirm_product_insert_fingerprint_drift_409(disposable_bbp_db: str):
    asyncio.run(_async_test_post_confirm_product_insert_fingerprint_drift_409(disposable_bbp_db))


async def _async_test_post_confirm_product_insert_fingerprint_drift_409(
    disposable_bbp_db: str,
) -> None:
    """Test A — insert after confirm, before apply locks: genuine catalog fingerprint drift."""
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-INS", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async with maker() as session:
            suffix = uuid.uuid4().hex[:6]
            session.add(
                Product(
                    sku=f"BBP-NEW-{suffix}",
                    slug=f"bbp-new-{suffix}",
                    name="Inserted after confirm",
                    category_id=ctx.category_id,
                    brand_id=ctx.brand_id,
                    base_price=Decimal("50"),
                    is_available=True,
                    is_active=True,
                    stock_unit=StockUnitEnum.PIECE,
                    specifications=get_default_specifications(),
                )
            )
            await session.commit()

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            with pytest.raises(HTTPException) as exc_info:
                await apply_operation(
                    session,
                    operation_id,
                    actor=actor,
                    idempotency_key="drift-insert-post-confirm",
                )
            assert exc_info.value.status_code == 409

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("100.00"))
    finally:
        await engine.dispose()


def test_concurrent_product_insert_blocked_until_apply_completes(
    disposable_bbp_db: str, monkeypatch
):
    asyncio.run(
        _async_test_concurrent_product_insert_blocked_until_apply_completes(
            disposable_bbp_db, monkeypatch
        )
    )


async def _async_test_concurrent_product_insert_blocked_until_apply_completes(
    disposable_bbp_db: str,
    monkeypatch,
) -> None:
    """Test B — FK insert blocks on brand FOR UPDATE; apply must not wait on competitor commit."""
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-INS", "100", None)],
    )
    install_apply_cohort_snapshot_hook(monkeypatch)
    inserted_sku = f"BBP-NEW-{uuid.uuid4().hex[:6]}"
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        coord = ApplyRaceCoordinator(wait_for_competitor_before_cohort_return=False)

        async def _apply_coro():
            async with maker() as session:
                actor = await _load_actor(session, ctx.admin_id)
                return await apply_operation(
                    session,
                    operation_id,
                    actor=actor,
                    idempotency_key="insert-serialized",
                )

        async def _competitor(_coord: ApplyRaceCoordinator) -> None:
            async with maker() as session:
                session.add(
                    Product(
                        sku=inserted_sku,
                        slug=inserted_sku.lower(),
                        name="Inserted during apply lock",
                        category_id=ctx.category_id,
                        brand_id=ctx.brand_id,
                        base_price=Decimal("50"),
                        is_available=True,
                        is_active=True,
                        stock_unit=StockUnitEnum.PIECE,
                        specifications=get_default_specifications(),
                    )
                )
                await session.commit()

        apply_result, race = await run_apply_with_race(
            _apply_coro(), _competitor, coordinator=coord
        )
        assert race.snapshot_product_count == 1
        assert race.competitor_committed_after_snapshot
        assert apply_result.status == "applied"

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
            assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("110.00"))
            extra = (
                await session.execute(select(Product).where(Product.sku == inserted_sku))
            ).scalar_one_or_none()
            assert extra is not None
    finally:
        await engine.dispose()


def test_concurrent_brand_id_change_during_apply_conflict(disposable_bbp_db: str, monkeypatch):
    asyncio.run(
        _async_test_concurrent_brand_id_change_during_apply_conflict(disposable_bbp_db, monkeypatch)
    )


async def _async_test_concurrent_brand_id_change_during_apply_conflict(
    disposable_bbp_db: str, monkeypatch
) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-BRAND", "100", None)],
        extra_brand=True,
    )
    try:
        async with maker() as session:
            other_brand_id = (
                await session.execute(select(Brand.id).where(Brand.id != ctx.brand_id))
            ).scalar_one()

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async def _competitor(_coord) -> None:
            async with maker() as session:
                product = await session.get(Product, ctx.product_ids[0])
                assert product is not None
                product.brand_id = other_brand_id
                await session.commit()

        drift_exc, coord = await _apply_expect_conflict_during_race(
            maker,
            ctx,
            operation_id,
            "drift-brand",
            monkeypatch,
            _competitor,
        )
        assert coord.snapshot_product_count == 1
        assert drift_exc is not None
        assert drift_exc.status_code == 409

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("100.00"))
    finally:
        await engine.dispose()


def test_mid_loop_price_write_failure_rolls_back(disposable_bbp_db: str, monkeypatch):
    asyncio.run(_async_test_mid_loop_price_write_failure_rolls_back(disposable_bbp_db, monkeypatch))


async def _async_test_mid_loop_price_write_failure_rolls_back(
    disposable_bbp_db: str, monkeypatch
) -> None:
    from app.crud import platform as crud_platform

    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-RB1", "100", None), ("BBP-RB2", "100", None)],
    )
    original_record = crud_platform.record_product_change
    calls = {"n": 0}

    async def _fail_on_second(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] >= 2:
            raise RuntimeError("simulated price write failure")
        return await original_record(*args, **kwargs)

    monkeypatch.setattr(crud_platform, "record_product_change", _fail_on_second)
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            with pytest.raises(RuntimeError, match="simulated price write failure"):
                await apply_operation(
                    session,
                    operation_id,
                    actor=actor,
                    idempotency_key="rollback",
                )

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("100.00"))
        assert prices[ctx.product_ids[1]][0] == decimal_to_api_string(Decimal("100.00"))
    finally:
        await engine.dispose()


def test_retry_apply_after_success_is_idempotent(disposable_bbp_db: str):
    asyncio.run(_async_test_retry_apply_after_success_is_idempotent(disposable_bbp_db))


async def _async_test_retry_apply_after_success_is_idempotent(disposable_bbp_db: str) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-RETRY", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            first = await apply_operation(
                session,
                operation_id,
                actor=actor,
                idempotency_key="retry-key",
            )

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            second = await apply_operation(
                session,
                operation_id,
                actor=actor,
                idempotency_key="retry-key",
            )

        assert first.model_dump() == second.model_dump()
        assert first.status == "applied"
        assert first.applied_count == 1
    finally:
        await engine.dispose()


def test_original_price_unchanged_after_apply(disposable_bbp_db: str):
    asyncio.run(_async_test_original_price_unchanged_after_apply(disposable_bbp_db))


async def _async_test_original_price_unchanged_after_apply(disposable_bbp_db: str) -> None:
    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-ORIG", "100", "150")],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            applied = await apply_operation(
                session,
                operation_id,
                actor=actor,
                idempotency_key="orig-unchanged",
            )
        assert applied.applied_count == 1

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[0]][0] == decimal_to_api_string(Decimal("110.00"))
        assert prices[ctx.product_ids[0]][1] == decimal_to_api_string(Decimal("150.00"))
    finally:
        await engine.dispose()


def test_concurrent_soft_delete_during_apply_fingerprint_drift(disposable_bbp_db: str, monkeypatch):
    asyncio.run(
        _async_test_concurrent_soft_delete_during_apply_fingerprint_drift(
            disposable_bbp_db, monkeypatch
        )
    )


async def _async_test_concurrent_soft_delete_during_apply_fingerprint_drift(
    disposable_bbp_db: str, monkeypatch
) -> None:
    from datetime import UTC, datetime

    engine, maker, ctx = await _prepare_db(
        disposable_bbp_db,
        product_specs=[("BBP-DEL", "100", None), ("BBP-DEL2", "100", None)],
    )
    try:
        async with maker() as session:
            actor = await _load_actor(session, ctx.admin_id)
            operation_id = await confirm_operation(session, brand_id=ctx.brand_id, actor=actor)

        async def _competitor(_coord) -> None:
            async with maker() as session:
                product = await session.get(Product, ctx.product_ids[0])
                assert product is not None
                product.deleted_at = datetime.now(UTC)
                await session.commit()

        drift_exc, coord = await _apply_expect_conflict_during_race(
            maker,
            ctx,
            operation_id,
            "drift-delete",
            monkeypatch,
            _competitor,
        )
        assert coord.snapshot_product_count == 2
        assert drift_exc is not None
        assert drift_exc.status_code == 409

        async with maker() as session:
            prices = await _product_prices(session, ctx.product_ids)
        assert prices[ctx.product_ids[1]][0] == decimal_to_api_string(Decimal("100.00"))
    finally:
        await engine.dispose()


TEST_MATRIX = {
    "same_operation_same_idem_key_serializes_and_replays": (
        "test_concurrent_apply_same_operation_same_idem_key"
    ),
    "same_operation_different_idem_keys_no_double_apply": (
        "test_concurrent_apply_same_operation_different_idem_keys"
    ),
    "two_confirmed_operations_advisory_lock_eventual_consistency": (
        "test_concurrent_apply_two_confirmed_operations_same_brand"
    ),
    "base_price_drift_during_apply_409_no_partial_writes": (
        "test_concurrent_base_price_update_during_apply_is_drift"
    ),
    "product_insert_fingerprint_drift_409": (
        "test_post_confirm_product_insert_fingerprint_drift_409"
    ),
    "product_insert_serialized_during_apply_lock": (
        "test_concurrent_product_insert_blocked_until_apply_completes"
    ),
    "product_insert_fingerprint_drift_409_legacy_name": (
        "test_concurrent_product_insert_during_apply_fingerprint_drift"
    ),
    "brand_id_change_during_apply_409": ("test_concurrent_brand_id_change_during_apply_conflict"),
    "mid_loop_failure_rolls_back_prices": "test_mid_loop_price_write_failure_rolls_back",
    "retry_after_success_idempotent_200": "test_retry_apply_after_success_is_idempotent",
    "original_price_unchanged_after_apply": "test_original_price_unchanged_after_apply",
    "soft_delete_fingerprint_drift_409": (
        "test_concurrent_soft_delete_during_apply_fingerprint_drift"
    ),
}
