"""Transactional enqueue and lease-based, revision-fenced outbox operations.

Callers own every transaction. External HTTP must occur only after a claim commits.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models.torob import TorobDispatchGate, TorobOutbox
from app.services.torob.webhook import MAX_BATCH, Item, Outcome, validate_item

MAX_ATTEMPTS = 8
LEASE_SECONDS = 90
# Shared gate spaces *starts* and acknowledgements, safely below 20 requests/min.
SPACING_SECONDS = 5


@dataclass(frozen=True)
class Claimed:
    row_id: int
    revision: int
    attempt: int
    item: Item


@dataclass(frozen=True)
class Batch:
    lease_token: str
    lease_until: datetime
    rows: tuple[Claimed, ...]


def backoff(attempt: int, requested: int = 0) -> int:
    return max(min(3600, 15 * (2 ** max(0, min(8, attempt) - 1))), max(0, min(86400, requested)))


async def enqueue(db: AsyncSession, item: Item, *, site_origin: str) -> None:
    """Upsert in the caller's catalog transaction; never commit or call Torob."""
    validate_item(item, site_origin)
    stamp = func.clock_timestamp()
    stmt = insert(TorobOutbox).values(
        product_id=item.product_id, page_url=item.page_url,
        revision=1, status="pending", attempts=0,
        next_attempt_at=stamp, created_at=stamp, updated_at=stamp,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_torob_outbox_product_url",
        set_={
            "revision": TorobOutbox.revision + 1,
            "status": "pending", "attempts": 0, "next_attempt_at": stamp,
            "lease_token": None, "lease_until": None, "accepted_at": None,
            "last_error": None, "updated_at": stamp,
        },
    )
    await db.execute(stmt)


async def _locked_gate(db: AsyncSession, *, skip_locked: bool = False) -> TorobDispatchGate | None:
    gate = await db.scalar(
        select(TorobDispatchGate).where(TorobDispatchGate.id == 1).with_for_update(skip_locked=skip_locked)
    )
    if gate is None and not skip_locked:
        raise RuntimeError("Torob dispatch gate missing; migration required")
    return gate


async def _db_now(db: AsyncSession) -> datetime:
    now = await db.scalar(select(func.clock_timestamp()))
    if now is None:
        raise RuntimeError("Torob database clock unavailable")
    return now


async def claim_batch(db: AsyncSession) -> Batch | None:
    """Acquire one shop-wide lease and <=100 due records in one transaction."""
    gate = await _locked_gate(db, skip_locked=True)
    if gate is None or gate.paused_reason:
        return None
    now = await _db_now(db)
    if gate.next_send_at > now or (gate.lease_until is not None and gate.lease_until > now):
        return None
    expired = and_(TorobOutbox.status == "leased", TorobOutbox.lease_until <= now)
    due = and_(TorobOutbox.status == "pending", TorobOutbox.next_attempt_at <= now)
    # A worker may crash on its last attempt. Retain the record for manual review.
    await db.execute(
        update(TorobOutbox).where(or_(expired, due), TorobOutbox.attempts >= MAX_ATTEMPTS).values(
            status="dead", lease_token=None, lease_until=None,
            last_error="attempts_exhausted", updated_at=now,
        )
    )
    rows = (await db.scalars(
        select(TorobOutbox)
        .where(or_(expired, due), TorobOutbox.attempts < MAX_ATTEMPTS)
        .order_by(TorobOutbox.next_attempt_at, TorobOutbox.id)
        .limit(MAX_BATCH)
        .with_for_update(skip_locked=True)
    )).all()
    if not rows:
        return None
    token = str(uuid4())
    until = now + timedelta(seconds=LEASE_SECONDS)
    gate.lease_token = token
    gate.lease_until = until
    gate.next_send_at = now + timedelta(seconds=SPACING_SECONDS)
    claimed = []
    for row in rows:
        row.attempts += 1
        row.status = "leased"
        row.lease_token = token
        row.lease_until = until
        claimed.append(Claimed(row.id, row.revision, row.attempts, Item(row.product_id, row.page_url)))
    await db.flush()
    return Batch(token, until, tuple(claimed))


async def finalize_batch(db: AsyncSession, batch: Batch, outcome: Outcome) -> int:
    """Only acknowledge the exact revision and lease that was sent."""
    gate = await _locked_gate(db)
    if gate.lease_token != batch.lease_token:
        return 0
    now = await _db_now(db)
    # No response body or exception text is persisted.
    code = outcome.code[:64]
    delay = SPACING_SECONDS
    if outcome.kind == "pause":
        gate.paused_reason = code
    elif outcome.kind == "retry":
        delay = max(delay, backoff(max(row.attempt for row in batch.rows), outcome.retry_after))
    gate.next_send_at = max(gate.next_send_at, now + timedelta(seconds=delay))
    gate.lease_token = gate.lease_until = None
    matched = 0
    for row in batch.rows:
        values: dict[str, str | int | datetime | None] = {
            "lease_token": None, "lease_until": None, "updated_at": now,
            "accepted_at": None, "last_error": code,
        }
        if outcome.kind == "accepted":
            values.update(status="accepted", accepted_at=now, last_error=None)
        elif outcome.kind == "pause":
            # Credentials/redirects require review, not consumption of retry budget.
            values.update(status="pending", attempts=max(0, row.attempt - 1), next_attempt_at=now)
        elif outcome.kind == "dead" or row.attempt >= MAX_ATTEMPTS:
            values.update(status="dead")
        else:
            values.update(status="pending", next_attempt_at=now + timedelta(seconds=backoff(row.attempt, outcome.retry_after)))
        result = await db.execute(
            update(TorobOutbox)
            .where(
                TorobOutbox.id == row.row_id,
                TorobOutbox.revision == row.revision,
                TorobOutbox.lease_token == batch.lease_token,
                TorobOutbox.status == "leased",
            )
            .values(**values)
        )
        matched += result.rowcount
    await db.flush()
    return matched


async def resume_paused_gate(db: AsyncSession) -> None:
    """Explicit operator primitive; no auto-unpause of auth/domain/redirect failures."""
    gate = await _locked_gate(db)
    now = await _db_now(db)
    if gate.lease_until is not None and gate.lease_until > now:
        raise RuntimeError("dispatch lease still active")
    gate.paused_reason = None
    await db.flush()
