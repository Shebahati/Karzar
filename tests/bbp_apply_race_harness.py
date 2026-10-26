"""Synchronization helpers for brand bulk pricing apply-phase concurrency tests."""

from __future__ import annotations

import asyncio
import contextvars
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.services import brand_bulk_pricing_service as bbp_service

_apply_race: contextvars.ContextVar[ApplyRaceCoordinator | None] = contextvars.ContextVar(
    "bbp_apply_race",
    default=None,
)


@dataclass
class ApplyRaceCoordinator:
    """Barrier-based ordering between apply cohort snapshot and a competitor txn."""

    snapshot_reached: asyncio.Event = field(default_factory=asyncio.Event)
    competitor_done: asyncio.Event = field(default_factory=asyncio.Event)
    snapshot_product_count: int | None = None
    competitor_committed_after_snapshot: bool = False

    def record_snapshot(self, product_count: int) -> None:
        self.snapshot_product_count = product_count
        self.snapshot_reached.set()


def apply_race_context(coordinator: ApplyRaceCoordinator) -> contextvars.Token:
    return _apply_race.set(coordinator)


def reset_apply_race_context(token: contextvars.Token) -> None:
    _apply_race.reset(token)


def install_apply_cohort_snapshot_hook(
    monkeypatch: Any,
) -> Callable[[], None]:
    """Patch cohort fetch so races run only during apply (not preview/confirm)."""
    original_fetch = bbp_service._fetch_brand_products

    async def _fetch_with_apply_barrier(db, brand_id: int):
        products = await original_fetch(db, brand_id)
        coordinator = _apply_race.get()
        if coordinator is not None:
            coordinator.record_snapshot(len(products))
            await coordinator.competitor_done.wait()
        return products

    monkeypatch.setattr(bbp_service, "_fetch_brand_products", _fetch_with_apply_barrier)
    return lambda: monkeypatch.setattr(bbp_service, "_fetch_brand_products", original_fetch)


async def run_apply_with_race(
    apply_coro: Awaitable[Any],
    competitor: Callable[[ApplyRaceCoordinator], Awaitable[None]],
    *,
    coordinator: ApplyRaceCoordinator | None = None,
) -> tuple[Any, ApplyRaceCoordinator]:
    coord = coordinator or ApplyRaceCoordinator()
    token = apply_race_context(coord)

    async def _competitor_wrapper() -> None:
        await coord.snapshot_reached.wait()
        await competitor(coord)
        coord.competitor_committed_after_snapshot = True
        coord.competitor_done.set()

    try:
        apply_result, _ = await asyncio.gather(apply_coro, _competitor_wrapper())
        return apply_result, coord
    finally:
        reset_apply_race_context(token)
