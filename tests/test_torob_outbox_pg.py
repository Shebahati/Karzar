"""Disposable PostgreSQL integration tests (explicit port; no application database).

Run only after the W2 migration has been applied to a fresh local fixture DB.
"""

import asyncio
import os
import unittest

from app.db.models.torob import TorobDispatchGate, TorobOutbox
from app.services.torob.dispatcher import dispatch_once
from app.services.torob.outbox import claim_batch, enqueue, finalize_batch, resume_paused_gate
from app.services.torob.webhook import Item, Outcome
from sqlalchemy import func, select, text, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

PORT = os.environ.get("TOROB_W2_DISPOSABLE_PORT")
ORIGIN = "https://www.karzartools.com"


def item(i):
    return Item(i, f"{ORIGIN}/product/model-{i}")


@unittest.skipUnless(PORT, "requires explicitly provisioned disposable Torob W2 PostgreSQL")
class PostgreSQLOutboxTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        # Hard-coded test database and credentials, never reuse app settings/DSN.
        if not PORT.isdigit() or not (1024 <= int(PORT) <= 65535):
            self.fail("invalid disposable database port")
        self.engine = create_async_engine(f"postgresql+asyncpg://torob_w2_fixture:torob_w2_fixture_password@127.0.0.1:{PORT}/torob_w2_disposable")
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        async with self.sessions() as db, db.begin():
            identity = await db.scalar(text("SELECT current_database()"))
            self.assertEqual(identity, "torob_w2_disposable")
            marker = await db.scalar(text("SELECT marker FROM torob_w2_fixture_marker"))
            self.assertEqual(marker, "TOROB_W2_DISPOSABLE_ONLY")
            await db.execute(text("TRUNCATE torob_outbox RESTART IDENTITY"))
            await db.execute(update(TorobDispatchGate).values(
                next_send_at=func.clock_timestamp(), lease_token=None, lease_until=None, paused_reason=None,
            ))

    async def asyncTearDown(self):
        await self.engine.dispose()

    async def add(self, *items):
        async with self.sessions() as db, db.begin():
            for value in items:
                await enqueue(db, value, site_origin=ORIGIN)

    async def claim(self):
        async with self.sessions() as db, db.begin():
            return await claim_batch(db)

    async def finish(self, batch, outcome):
        async with self.sessions() as db, db.begin():
            return await finalize_batch(db, batch, outcome)

    async def rows(self):
        async with self.sessions() as db:
            return (await db.scalars(select(TorobOutbox).order_by(TorobOutbox.id))).all()

    async def advance(self, *, expire=False, due=False):
        async with self.sessions() as db, db.begin():
            past = text("clock_timestamp() - interval '100 seconds'")
            values = {"next_send_at": past}
            if expire:
                values["lease_until"] = past
                await db.execute(update(TorobOutbox).where(TorobOutbox.status == "leased").values(lease_until=past))
            if due:
                await db.execute(update(TorobOutbox).where(TorobOutbox.status == "pending").values(next_attempt_at=past))
            await db.execute(update(TorobDispatchGate).values(**values))

    async def test_transaction_rollback_dedup_and_identity(self):
        async with self.sessions() as db:
            await enqueue(db, item(1), site_origin=ORIGIN)
            await db.rollback()
        self.assertEqual(await self.rows(), [])
        await self.add(item(1), item(1), Item(1, ORIGIN + "/product/old-slug"))
        rows = await self.rows()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].revision, 2)

    async def test_fence_new_change_during_send(self):
        await self.add(item(1))
        first = await self.claim()
        await self.add(item(1))
        self.assertEqual(await self.finish(first, Outcome("accepted", "accepted")), 0)
        row = (await self.rows())[0]
        self.assertEqual((row.status, row.revision), ("pending", 2))
        await self.advance()
        second = await self.claim()
        self.assertEqual(await self.finish(second, Outcome("accepted", "accepted")), 1)
        row = (await self.rows())[0]
        self.assertEqual(row.status, "accepted")
        self.assertIsNotNone(row.accepted_at)

    async def test_shared_rate_gate_and_batch_limit(self):
        await self.add(*(item(i) for i in range(1, 106)))
        results = await asyncio.gather(self.claim(), self.claim())
        batches = [b for b in results if b is not None]
        self.assertEqual(len(batches), 1)
        self.assertEqual(len(batches[0].rows), 100)
        self.assertIsNone(await self.claim())
        await self.finish(batches[0], Outcome("accepted", "accepted"))
        self.assertIsNone(await self.claim())
        await self.advance()
        second = await self.claim()
        self.assertEqual(len(second.rows), 5)

    async def test_crash_reclaim_and_stale_ack(self):
        await self.add(item(1))
        first = await self.claim()
        await self.advance(expire=True)
        second = await self.claim()
        self.assertNotEqual(first.lease_token, second.lease_token)
        self.assertEqual(second.rows[0].attempt, 2)
        self.assertEqual(await self.finish(first, Outcome("accepted", "accepted")), 0)
        self.assertEqual(await self.finish(second, Outcome("accepted", "accepted")), 1)

    async def test_backoff_pause_and_dead(self):
        await self.add(item(1))
        first = await self.claim()
        await self.finish(first, Outcome("retry", "http_429", 120))
        row = (await self.rows())[0]
        self.assertEqual(row.status, "pending")
        self.assertGreaterEqual((row.next_attempt_at-row.updated_at).total_seconds(), 119)
        await self.advance(due=True)
        second = await self.claim()
        await self.finish(second, Outcome("pause", "http_401"))
        await self.advance(due=True)
        self.assertIsNone(await self.claim())
        async with self.sessions() as db, db.begin():
            await resume_paused_gate(db)
        third = await self.claim()
        await self.finish(third, Outcome("dead", "http_400"))
        self.assertEqual((await self.rows())[0].status, "dead")

    async def test_attempt_exhaustion_preserves_history(self):
        await self.add(item(1))
        async with self.sessions() as db, db.begin():
            await db.execute(update(TorobOutbox).values(attempts=7))
        batch = await self.claim()
        self.assertEqual(batch.rows[0].attempt, 8)
        await self.finish(batch, Outcome("retry", "network_or_timeout"))
        row = (await self.rows())[0]
        self.assertEqual(row.status, "dead")
        self.assertEqual(row.attempts, 8)
        self.assertIsNone(row.lease_token)

    async def test_dispatcher_commits_before_sender(self):
        await self.add(item(1))
        async def sender(items):
            self.assertEqual(items, (item(1),))
            # Independent DB session can see the committed lease, plus a new change.
            self.assertEqual((await self.rows())[0].status, "leased")
            await self.add(item(1))
            return Outcome("accepted", "accepted")
        report = await dispatch_once(self.sessions, sender)
        self.assertEqual((report.result, report.claimed, report.finalized), ("accepted", 1, 0))
        self.assertEqual((await self.rows())[0].status, "pending")
