"""Synchronization helpers for brand bulk pricing apply-phase concurrency tests."""

from __future__ import annotations

import asyncio
import contextvars
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from app.services import brand_bulk_pricing_service as bbp_service

DEFAULT_RACE_WAIT_SECONDS = 60.0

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
    """When True (default), apply waits for competitor commit before cohort fetch returns.

    When False, apply proceeds after recording snapshot while competitor may still be
    blocked on brand-row FK checks — used for insert-serialization tests only.
    """
    wait_for_competitor_before_cohort_return: bool = True
    wait_timeout_seconds: float = DEFAULT_RACE_WAIT_SECONDS

    def record_snapshot(self, product_count: int) -> None:
        """Record cohort size once — apply may call cohort fetch twice after the race."""
        if self.snapshot_reached.is_set():
            return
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
        if coordinator is not None and not coordinator.snapshot_reached.is_set():
            coordinator.record_snapshot(len(products))
            if coordinator.wait_for_competitor_before_cohort_return:
                await asyncio.wait_for(
                    coordinator.competitor_done.wait(),
                    timeout=coordinator.wait_timeout_seconds,
                )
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
        try:
            await asyncio.wait_for(
                coord.snapshot_reached.wait(),
                timeout=coord.wait_timeout_seconds,
            )
            await competitor(coord)
            coord.competitor_committed_after_snapshot = True
        finally:
            coord.competitor_done.set()

    try:
        apply_result, _ = await asyncio.wait_for(
            asyncio.gather(apply_coro, _competitor_wrapper()),
            timeout=coord.wait_timeout_seconds,
        )
        return apply_result, coord
    finally:
        coord.competitor_done.set()
        reset_apply_race_context(token)
