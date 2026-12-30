"""Real PostgreSQL W3B tests, exclusively on the marked disposable container."""

import os
import unittest
from unittest.mock import AsyncMock, patch

import asyncpg
from app.core.config import settings
from app.services.torob.contract import Query
from app.services.torob.dispatcher import dispatch_configured_once
from app.services.torob.outbox import claim_batch, finalize_batch
from app.services.torob.reconcile import reconcile_once
from app.services.torob.service import list_products
from app.services.torob.webhook import Outcome
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

PORT = os.environ.get("TOROB_W3B_DISPOSABLE_PORT")
ORIGIN = "https://www.karzartools.com"


@unittest.skipUnless(PORT, "requires explicitly provisioned disposable W3B PostgreSQL")
class PostgreSQLReconcileTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not PORT.isdigit() or not 1024 <= int(PORT) <= 65535:
            self.fail("invalid disposable port")
        self.conn = await asyncpg.connect(
            host="127.0.0.1", port=int(PORT), user="torob_w3a_fixture",
            password="torob_w3a_fixture_password", database="torob_w3a_disposable",
        )
        self.addAsyncCleanup(self.conn.close)
        self.assertEqual(await self.conn.fetchval("SELECT current_database()"), "torob_w3a_disposable")
        self.assertEqual(await self.conn.fetchval("SELECT marker FROM torob_w3b_fixture_marker"), "TOROB_W3B_DISPOSABLE_ONLY")
        self.engine = create_async_engine(
            f"postgresql+asyncpg://torob_w3a_fixture:torob_w3a_fixture_password@127.0.0.1:{PORT}/torob_w3a_disposable"
        )
        self.addAsyncCleanup(self.engine.dispose)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False, autoflush=False)
        await self.conn.execute("""
            UPDATE torob_capture_control SET enabled=false WHERE id=1;
            TRUNCATE products, product_images, categories, torob_product_change,
                torob_outbox, torob_reconcile_snapshot RESTART IDENTITY;
            INSERT INTO categories (id,name) VALUES (1,'A'),(2,'B');
            UPDATE torob_dispatch_gate SET next_send_at=clock_timestamp(),lease_token=NULL,
                lease_until=NULL,paused_reason=NULL;
            UPDATE torob_reconcile_state SET cursor=0,last_completed_at=NULL,
                next_scan_at=clock_timestamp();
        """)
        for name, value in {
            "TOROB_PUBLIC_SITE_ORIGIN": ORIGIN,
            "STOREFRONT_REQUIRE_MATERIALIZED_IMAGES": False,
            "PUBLIC_ASSET_BASE": "https://api.karzartools.com",
        }.items():
            old = getattr(settings, name)
            setattr(settings, name, value)
            self.addCleanup(setattr, settings, name, old)

    async def switch(self, enabled):
        await self.conn.execute("UPDATE torob_capture_control SET enabled=$1 WHERE id=1", enabled)

    async def product(self, pid, slug, category=1):
        await self.conn.execute("""
            INSERT INTO products (id,slug,sku,name,category_id,base_price,created_at,updated_at)
            VALUES ($1,$2,$3,'Example',$4,100,'2026-01-01T00:00:00Z','2026-01-01T00:00:00Z')
        """, pid, slug, f"sku-{pid}", category)
        await self.conn.execute("""
            INSERT INTO product_images (id,product_id,image_url)
            VALUES ($1,$1,'https://api.karzartools.com/static/uploads/example.jpg')
        """, pid)

    async def batch(self, size=200):
        return await reconcile_once(self.sessions, interval_seconds=900, batch_size=size)

    async def sweep(self, size=200):
        reports = []
        for _ in range(10):
            report = await self.batch(size)
            reports.append(report)
            if report.result == "complete":
                return reports
            self.assertEqual(report.result, "batch")
        self.fail("sweep did not finish")

    async def due(self):
        await self.conn.execute("UPDATE torob_reconcile_state SET next_scan_at=clock_timestamp()")

    async def queue(self):
        return [tuple(r) for r in await self.conn.fetch("""
            SELECT product_id,page_url,revision,status FROM torob_outbox ORDER BY product_id,page_url COLLATE "C"
        """)]

    async def test_initial_keyset_and_unchanged_sweep(self):
        await self.product(1, "one")
        await self.product(2, "two")
        self.assertEqual((await self.batch()).result, "capture_disabled")
        self.assertEqual(await self.queue(), [])
        await self.switch(True)
        reports = await self.sweep(1)
        self.assertEqual([(r.result,r.scanned,r.changed) for r in reports],
                         [("batch",1,1),("batch",1,1),("complete",0,0)])
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM torob_reconcile_snapshot"), 2)
        first = await self.queue()
        self.assertEqual(first, [(1,ORIGIN+"/product/one",1,"pending"), (2,ORIGIN+"/product/two",1,"pending")])
        self.assertEqual((await self.batch()).result, "not_due")
        await self.due()
        reports = await self.sweep(1)
        self.assertEqual(sum(r.changed for r in reports), 0)
        self.assertEqual(await self.queue(), first)
        # Simulate a capture gap, including an out-of-band SQL write.
        await self.switch(False)
        await self.conn.execute("UPDATE products SET base_price=901 WHERE id=1")
        await self.switch(True)
        await self.due()
        reports = await self.sweep()
        self.assertEqual(sum(r.changed for r in reports), 1)
        self.assertEqual((await self.queue())[0], (1,ORIGIN+"/product/one",2,"pending"))

    async def test_rename_removal_and_no_image(self):
        await self.product(1, "one")
        await self.product(2, "two")
        await self.product(3, "three")
        await self.switch(True)
        await self.sweep()
        await self.switch(False)
        await self.conn.execute("""
            UPDATE products SET slug='new-one' WHERE id=1;
            DELETE FROM products WHERE id=2;
            DELETE FROM product_images WHERE product_id=3;
        """)
        await self.switch(True)
        await self.due()
        reports = await self.sweep()
        self.assertEqual(sum(r.changed for r in reports), 3)
        self.assertEqual(await self.queue(), [
            (1,ORIGIN+"/product/new-one",1,"pending"), (1,ORIGIN+"/product/one",2,"pending"),
            (2,ORIGIN+"/product/two",2,"pending"), (3,ORIGIN+"/product/three",2,"pending"),
        ])
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM torob_reconcile_snapshot"), 1)
        await self.due()
        self.assertEqual(sum(r.changed for r in await self.sweep()), 0)

    async def test_timestamp_and_sort_use_source_marker(self):
        await self.product(1, "one")
        await self.product(2, "two", category=2)
        await self.switch(True)
        await self.conn.execute("UPDATE categories SET name='renamed' WHERE id=2")
        await self.conn.execute("UPDATE products SET base_price=222 WHERE id=1")
        expected = {r["product_id"]: r["changed_at"] for r in await self.conn.fetch("SELECT product_id,changed_at FROM torob_product_change")}
        async with self.sessions() as db:
            response = await list_products(db, Query(mode="page", page=1, sort="date_updated_desc"))
        self.assertEqual([r.page_unique for r in response.products], ["1","2"])
        self.assertEqual(response.products[0].current_price, 222)
        self.assertEqual(response.products[1].category_name, "renamed")
        for row in response.products:
            self.assertEqual(row.date_updated, expected[int(row.page_unique)])

    async def test_reconcile_fences_inflight(self):
        await self.product(1, "one")
        await self.switch(True)
        await self.sweep()
        async with self.sessions() as db, db.begin():
            batch = await claim_batch(db)
        self.assertIsNotNone(batch)
        await self.switch(False)
        await self.conn.execute("UPDATE products SET base_price=999 WHERE id=1")
        await self.switch(True)
        await self.due()
        await self.sweep()
        async with self.sessions() as db, db.begin():
            self.assertEqual(await finalize_batch(db, batch, Outcome("accepted","accepted")), 0)
        self.assertEqual(await self.queue(), [(1,ORIGIN+"/product/one",2,"pending")])

    async def test_cursor_lock_and_atomic_rollback(self):
        await self.product(1, "one")
        await self.product(2, "two")
        await self.switch(True)
        async with self.conn.transaction():
            await self.conn.fetchval("SELECT id FROM torob_reconcile_state WHERE id=1 FOR UPDATE")
            self.assertEqual((await self.batch()).result, "busy_or_missing")
        with patch("app.services.torob.reconcile.fingerprint", side_effect=["a"*64, RuntimeError("synthetic")]):
            with self.assertRaises(RuntimeError):
                await self.batch()
        self.assertEqual(await self.queue(), [])
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM torob_product_change"), 0)
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM torob_reconcile_snapshot"), 0)
        self.assertEqual(await self.conn.fetchval("SELECT cursor FROM torob_reconcile_state"), 0)
        self.assertEqual(sum(r.changed for r in await self.sweep()), 2)

    async def test_configured_dispatch_capture_gate_and_mock_sender(self):
        await self.product(1, "one")
        await self.switch(True)
        await self.sweep()
        await self.switch(False)
        with patch.multiple(settings, TOROB_WORKER_ENABLED=True, TOROB_API_ENABLED=True,
                            TOROB_WEBHOOK_ENABLED=True, TOROB_WEBHOOK_TOKEN=SecretStr("synthetic-token")):
            with patch("app.services.torob.dispatcher.send_webhook", new_callable=AsyncMock) as sender:
                sender.return_value = Outcome("accepted","accepted")
                self.assertEqual((await dispatch_configured_once(self.sessions)).result, "capture_disabled")
                sender.assert_not_awaited()
                await self.switch(True)
                result = await dispatch_configured_once(self.sessions)
                self.assertEqual((result.result,result.claimed,result.finalized), ("accepted",1,1))
                sender.assert_awaited_once()
                self.assertEqual(await self.queue(), [(1,ORIGIN+"/product/one",1,"accepted")])

    async def test_legacy_identity_survives_rename_and_deletion(self):
        await self.product(3474, "old-legacy")
        await self.product(6533, "legacy-excluded")
        await self.conn.execute("DELETE FROM product_images WHERE product_id=6533")
        await self.product(42, "normal")
        await self.switch(True)
        await self.sweep()

        async def lookup(query):
            async with self.sessions() as db:
                return (await list_products(db, query)).products

        rows = await lookup(Query(mode="uniques", values=("1106-1002", "3474", "42", "CBN-DR230")))
        self.assertEqual([r.page_unique for r in rows], ["1106-1002", "42"])
        self.assertEqual(await lookup(Query(mode="uniques", values=("3474",))), [])
        for url in (ORIGIN + "/product/old-legacy", ORIGIN + "/product/3474"):
            rows = await lookup(Query(mode="urls", values=(url,)))
            self.assertEqual([r.page_unique for r in rows], ["1106-1002"])
        rows = await lookup(Query(mode="cursor"))
        self.assertEqual([r.page_unique for r in rows], ["1106-1002", "42"])
        await self.conn.execute("UPDATE products SET slug='new-legacy',base_price=123 WHERE id=3474")
        rows = await lookup(Query(mode="uniques", values=("1106-1002",)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].page_url, ORIGIN + "/product/new-legacy")
        self.assertEqual(rows[0].current_price, 123)
        await self.conn.execute("DELETE FROM products WHERE id=3474")
        self.assertEqual(await lookup(Query(mode="uniques", values=("1106-1002",))), [])
        queue = await self.queue()
        self.assertEqual({(r[0], r[1]) for r in queue}, {
            (42, ORIGIN + "/product/normal"),
            (3474, ORIGIN + "/product/old-legacy"),
            (3474, ORIGIN + "/product/new-legacy"),
        })
        with patch.multiple(settings, TOROB_WORKER_ENABLED=True, TOROB_API_ENABLED=True,
                            TOROB_WEBHOOK_ENABLED=True, TOROB_WEBHOOK_TOKEN=SecretStr("synthetic-token")):
            with patch("app.services.torob.dispatcher.send_webhook", new_callable=AsyncMock) as sender:
                sender.return_value = Outcome("accepted", "accepted")
                result = await dispatch_configured_once(self.sessions)
                self.assertEqual((result.result, result.claimed, result.finalized), ("accepted", 3, 3))
                sender.assert_awaited_once()
                self.assertEqual({
                    (item.wire()["page_unique"], item.page_url) for item in sender.call_args.args[0]
                }, {
                    ("42", ORIGIN + "/product/normal"),
                    ("1106-1002", ORIGIN + "/product/old-legacy"),
                    ("1106-1002", ORIGIN + "/product/new-legacy"),
                })
