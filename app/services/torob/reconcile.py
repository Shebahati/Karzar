"""Bounded, durable anti-entropy scan of the actual public Torob payload.

A scan does not send HTTP. One shop-wide row lock serializes batches; a
repeatable-read snapshot and the W3A source marker/outbox keep writes atomic.
Serialization/deadlock failures roll back the cursor and retry next tick.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import func, select, text, union
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import settings
from app.db.models.product import Product
from app.db.models.torob import TorobReconcileSnapshot, TorobReconcileState
from app.schemas.torob import TorobProduct
from app.services.torob.gates import capture_enabled, worker_blocker
from app.services.torob.presenter import present_product
from app.services.torob.service import public_product_options
from app.utils.public_catalog import storefront_public_product_filters

BATCH_SIZE = 200


@dataclass(frozen=True)
class ReconcileReport:
    result: str
    scanned: int = 0
    changed: int = 0


def fingerprint(row: TorobProduct) -> str:
    # Source timestamps change on capture/reconciliation itself. Excluding
    # date_updated prevents self-induced notification loops; date_added remains.
    payload = row.model_dump(mode="json", exclude={"date_updated"})
    wire = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(wire.encode("utf-8")).hexdigest()


async def reconcile_once(
    sessions: async_sessionmaker[AsyncSession], *, interval_seconds: int, batch_size: int = BATCH_SIZE,
) -> ReconcileReport:
    if not 1 <= batch_size <= BATCH_SIZE or not 300 <= interval_seconds <= 86400:
        raise ValueError("invalid reconciliation bounds")
    async with sessions() as db, db.begin():
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        if not await capture_enabled(db):
            return ReconcileReport("capture_disabled")
        state = await db.scalar(select(TorobReconcileState).where(
            TorobReconcileState.id == 1
        ).with_for_update(skip_locked=True))
        if state is None:
            return ReconcileReport("busy_or_missing")
        now = await db.scalar(select(func.clock_timestamp()))
        if now is None:
            raise RuntimeError("Torob database clock unavailable")
        if state.next_scan_at > now:
            return ReconcileReport("not_due")
        candidates = union(
            select(Product.id.label("pid")).where(
                Product.id > state.cursor, *storefront_public_product_filters(),
            ),
            select(TorobReconcileSnapshot.product_id.label("pid")).where(
                TorobReconcileSnapshot.product_id > state.cursor,
            ),
        ).subquery()
        ids = (await db.scalars(select(candidates.c.pid).order_by(candidates.c.pid).limit(batch_size))).all()
        if not ids:
            state.cursor = 0
            state.last_completed_at = now
            state.next_scan_at = now + timedelta(seconds=interval_seconds)
            return ReconcileReport("complete")

        products = (await db.scalars(
            select(Product).where(Product.id.in_(ids), *storefront_public_product_filters())
            .options(*public_product_options())
        )).all()
        by_id = {p.id: p for p in products}
        snapshots = (await db.scalars(
            select(TorobReconcileSnapshot).where(TorobReconcileSnapshot.product_id.in_(ids))
        )).all()
        previous = {s.product_id: s for s in snapshots}
        changed = 0
        for pid in ids:
            product = by_id.get(pid)
            row = present_product(product) if product is not None else None
            before = previous.get(pid)
            digest = fingerprint(row) if row is not None else None
            if (before is None and row is None) or (
                before is not None and row is not None and before.fingerprint == digest and before.slug == product.slug
            ):
                continue
            # Reuse the W3A transactional revision fence and canonical encoding.
            # A removal queues the last observed URL even if the source row is gone.
            await db.execute(text("""
                SELECT public.torob_capture_record(CAST(:pid AS integer),
                    CAST(:old_slug AS text), CAST(:new_slug AS text))
            """), {"pid": pid, "old_slug": before.slug if before else None,
                   "new_slug": product.slug if row is not None else None})
            if row is None:
                await db.delete(before)
            elif before is None:
                db.add(TorobReconcileSnapshot(product_id=pid, slug=product.slug, fingerprint=digest))
            else:
                before.slug = product.slug
                before.fingerprint = digest
            changed += 1
        state.cursor = ids[-1]
        return ReconcileReport("batch", len(ids), changed)


async def reconcile_configured_once(sessions: async_sessionmaker[AsyncSession]) -> ReconcileReport:
    blocker = worker_blocker()
    if blocker is not None:
        return ReconcileReport(blocker)
    return await reconcile_once(sessions, interval_seconds=settings.TOROB_RECONCILE_INTERVAL_SECONDS)
