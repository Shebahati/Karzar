"""Single dispatch cycle; external HTTP always runs outside DB transactions."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.services.torob.gates import capture_enabled, worker_blocker
from app.services.torob.outbox import claim_batch, finalize_batch
from app.services.torob.webhook import Item, Outcome, send_webhook


@dataclass(frozen=True)
class DispatchReport:
    result: str
    claimed: int = 0
    finalized: int = 0


async def dispatch_once(
    sessions: async_sessionmaker[AsyncSession],
    sender: Callable[[tuple[Item, ...]], Awaitable[Outcome]],
    *, require_capture: bool = False,
) -> DispatchReport:
    """Commit a claim, call sender outside every DB transaction, then finalize.

    Crash after upstream acceptance but before finalization is safe at-least-once
    delivery; a subsequent worker may notify again after lease expiry.
    """
    async with sessions() as db, db.begin():
        if require_capture and not await capture_enabled(db):
            return DispatchReport("capture_disabled")
        batch = await claim_batch(db)
    if batch is None:
        return DispatchReport("idle_or_paused")
    # Avoid intentionally starting an already-expired claim. The actual HTTP
    # client enforces a <=20s wall-clock timeout, with a much longer DB lease.
    if datetime.now(UTC) + timedelta(seconds=25) >= batch.lease_until:
        return DispatchReport("lease_too_close", len(batch.rows))
    result = await sender(tuple(row.item for row in batch.rows))
    async with sessions() as db, db.begin():
        completed = await finalize_batch(db, batch, result)
    return DispatchReport(result.kind, len(batch.rows), completed)


async def dispatch_configured_once(
    sessions: async_sessionmaker[AsyncSession],
) -> DispatchReport:
    """Worker entry point, gated separately from the API and capture."""
    blocker = worker_blocker()
    if blocker is not None:
        return DispatchReport(blocker)
    secret = settings.TOROB_WEBHOOK_TOKEN
    assert secret is not None

    async def sender(items: tuple[Item, ...]) -> Outcome:
        return await send_webhook(
            items, token=secret.get_secret_value(),
            site_origin=settings.TOROB_PUBLIC_SITE_ORIGIN,
            timeout_seconds=settings.TOROB_WEBHOOK_TIMEOUT_SECONDS,
        )

    return await dispatch_once(sessions, sender, require_capture=True)
