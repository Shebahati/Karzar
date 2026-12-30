"""W3A disposable PostgreSQL capture tests; never use application DB settings."""

import os
import unittest

import asyncpg
from app.db.models.torob import TorobDispatchGate
from app.services.torob.outbox import claim_batch, finalize_batch
from app.services.torob.presenter import page_url
from app.services.torob.webhook import Item, Outcome, validate_item
from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

PORT = os.environ.get("TOROB_W3A_DISPOSABLE_PORT")
ORIGIN = "https://www.karzartools.com"


def url(slug):
    return ORIGIN + "/product/" + slug


@unittest.skipUnless(PORT, "requires explicitly provisioned disposable W3A PostgreSQL")
class PostgreSQLCaptureTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        if not PORT.isdigit() or not 1024 <= int(PORT) <= 65535:
            self.fail("invalid disposable port")
        self.conn = await asyncpg.connect(
            host="127.0.0.1", port=int(PORT), user="torob_w3a_fixture",
            password="torob_w3a_fixture_password", database="torob_w3a_disposable",
        )
        self.addAsyncCleanup(self.conn.close)
        self.assertEqual(await self.conn.fetchval("SELECT current_database()"), "torob_w3a_disposable")
        self.assertEqual(
            await self.conn.fetchval("SELECT marker FROM torob_w3a_fixture_marker"),
            "TOROB_W3A_DISPOSABLE_ONLY",
        )
        # All destructive fixture resets occur after database identity verification.
        await self.conn.execute("""
            UPDATE torob_capture_control SET enabled=false WHERE id=1;
            TRUNCATE products, product_images, categories, torob_product_change, torob_outbox RESTART IDENTITY;
            INSERT INTO categories (id, name) VALUES (1,'A'), (2,'B');
            UPDATE torob_dispatch_gate SET next_send_at=clock_timestamp(), lease_token=NULL,
              lease_until=NULL, paused_reason=NULL;
        """)

    async def enable(self):
        await self.conn.execute("UPDATE torob_capture_control SET enabled=true WHERE id=1")

    async def product(self, pid, slug, active=True, category=1):
        await self.conn.execute("""
            INSERT INTO products (id,slug,sku,name,category_id,base_price,is_active)
            VALUES ($1,$2,$5,'Example',$3,100,$4)
        """, pid, slug, category, active, f'sku-{pid}')

    async def queue(self):
        return [tuple(r) for r in await self.conn.fetch("""
            SELECT product_id,page_url,revision,status,attempts
            FROM torob_outbox ORDER BY product_id,page_url COLLATE "C"
        """)]

    async def changes(self):
        return [tuple(r) for r in await self.conn.fetch("""
            SELECT product_id,revision,invalid_source_url
            FROM torob_product_change ORDER BY product_id
        """)]

    async def test_disabled_then_enable_and_rollback(self):
        self.assertFalse(await self.conn.fetchval("SELECT enabled FROM torob_capture_control WHERE id=1"))
        await self.product(1, "one")
        await self.conn.execute("UPDATE products SET base_price=200 WHERE id=1")
        self.assertEqual(await self.queue(), [])
        self.assertEqual(await self.changes(), [])
        await self.enable()
        transaction = self.conn.transaction()
        await transaction.start()
        await self.conn.execute("UPDATE products SET base_price=300 WHERE id=1")
        self.assertEqual(await self.queue(), [(1, url("one"), 1, "pending", 0)])
        self.assertEqual(await self.changes(), [(1, 1, False)])
        await transaction.rollback()
        self.assertEqual(await self.queue(), [])
        self.assertEqual(await self.changes(), [])
        self.assertEqual(await self.conn.fetchval("SELECT base_price FROM products WHERE id=1"), 200)
        await self.conn.execute("UPDATE products SET base_price=300 WHERE id=1")
        self.assertEqual(await self.queue(), [(1, url("one"), 1, "pending", 0)])

    async def test_new_public_product_and_switch_off(self):
        await self.enable()
        await self.product(1, "one")
        self.assertEqual(await self.queue(), [(1, url("one"), 1, "pending", 0)])
        self.assertEqual(await self.changes(), [(1, 1, False)])
        await self.conn.execute("UPDATE torob_capture_control SET enabled=false WHERE id=1")
        await self.conn.execute("UPDATE products SET base_price=999 WHERE id=1")
        await self.product(2, "two")
        self.assertEqual(await self.queue(), [(1, url("one"), 1, "pending", 0)])
        self.assertEqual(await self.changes(), [(1, 1, False)])

    async def test_bulk_price_availability_and_noop(self):
        await self.product(1, "one")
        await self.product(2, "two")
        await self.product(3, "hidden", False)
        await self.enable()
        await self.conn.execute("UPDATE products SET base_price=200")
        self.assertEqual(await self.changes(), [(1, 1, False), (2, 1, False)])
        stamp = await self.conn.fetchval("SELECT changed_at FROM torob_product_change WHERE product_id=1")
        await self.conn.execute("""
            UPDATE products SET base_price=base_price, updated_at=clock_timestamp(), stock_quantity=7,
                description='not part of Torob response'
        """)
        self.assertEqual(await self.changes(), [(1, 1, False), (2, 1, False)])
        await self.conn.execute("UPDATE products SET is_available=false, original_price=300 WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 2, False), (2, 1, False)])
        self.assertGreaterEqual(
            await self.conn.fetchval("SELECT changed_at FROM torob_product_change WHERE product_id=1"), stamp,
        )
        self.assertEqual(await self.queue(), [
            (1, url("one"), 2, "pending", 0), (2, url("two"), 1, "pending", 0),
        ])

    async def test_lifecycle_and_old_url(self):
        await self.enable()
        await self.product(1, "old", False)
        self.assertEqual(await self.queue(), [])
        await self.conn.execute("UPDATE products SET is_active=true WHERE id=1")
        await self.conn.execute("UPDATE products SET slug='new' WHERE id=1")
        self.assertEqual(await self.queue(), [
            (1, url("new"), 1, "pending", 0), (1, url("old"), 2, "pending", 0),
        ])
        await self.conn.execute("UPDATE products SET deleted_at=clock_timestamp() WHERE id=1")
        await self.conn.execute("UPDATE products SET base_price=400 WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 3, False)])
        await self.conn.execute("UPDATE products SET deleted_at=NULL WHERE id=1")
        await self.conn.execute("DELETE FROM products WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 5, False)])
        self.assertEqual(await self.queue(), [
            (1, url("new"), 4, "pending", 0), (1, url("old"), 2, "pending", 0),
        ])

    async def test_images_move_update_delete_and_parent_delete(self):
        await self.product(1, "one")
        await self.product(2, "two")
        await self.product(3, "hidden", False)
        await self.enable()
        await self.conn.execute("""
            INSERT INTO product_images (id,product_id,image_url) VALUES (11,1,'/a.jpg'), (12,3,'/h.jpg');
            UPDATE product_images SET updated_at=clock_timestamp() WHERE id=11;
            UPDATE product_images SET image_role='exact_model',is_primary=true,display_order=1 WHERE id=11;
            UPDATE product_images SET product_id=2 WHERE id=11;
        """)
        self.assertEqual(await self.changes(), [(1, 3, False), (2, 1, False)])
        await self.conn.execute("DELETE FROM product_images WHERE id=11")
        self.assertEqual(await self.changes(), [(1, 3, False), (2, 2, False)])
        await self.conn.execute("INSERT INTO product_images (id,product_id,image_url) VALUES (13,2,'/b.jpg')")
        await self.conn.execute("DELETE FROM products WHERE id=2")
        self.assertEqual(await self.changes(), [(1, 3, False), (2, 4, False)])
        self.assertEqual(await self.conn.fetchval("SELECT count(*) FROM product_images WHERE product_id=2"), 0)

    async def test_category_fanout_and_public_fields(self):
        await self.product(1, "one")
        await self.product(2, "two")
        await self.product(3, "hidden", False)
        await self.product(4, "other", category=2)
        await self.enable()
        await self.conn.execute("UPDATE categories SET name=name WHERE id=1")
        self.assertEqual(await self.changes(), [])
        await self.conn.execute("UPDATE categories SET name='changed' WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 1, False), (2, 1, False)])
        await self.conn.execute("""
            UPDATE products SET category_id=2, sku='changed', name='different', warranty_text='12 months',
                short_description='new', specifications='{"features":{"waterproof":true}}'::jsonb WHERE id=1
        """)
        self.assertEqual(await self.changes(), [(1, 2, False), (2, 1, False)])

    async def test_canonical_parity_and_invalid_diagnostic(self):
        for slug in ("one", "کولیس ۱۵۰", "a%?#+~._-", "1", "α😀", "a\tb", "١٢",
                     ".", "..", "00", "2", "a/b", "a\\b", " ", "\u00a0", "\u2003\x1c", "😀"*255):
            with self.subTest(slug=slug):
                actual = await self.conn.fetchval("SELECT torob_capture_url(1,$1)", slug)
                expected = page_url(slug, 1)
                self.assertEqual(actual, expected)
                if actual is not None:
                    validate_item(Item(1, actual), ORIGIN)
        await self.product(1, "valid")
        await self.enable()
        await self.conn.execute("UPDATE products SET slug='bad/slug' WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 1, True)])
        self.assertEqual(await self.queue(), [(1, url("valid"), 1, "pending", 0)])
        await self.conn.execute("UPDATE products SET base_price=500 WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 2, True)])
        self.assertEqual(len(await self.queue()), 1)
        await self.conn.execute("UPDATE products SET slug='new-valid' WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 3, True)])  # old invalid identity was also seen
        await self.conn.execute("UPDATE products SET base_price=501 WHERE id=1")
        self.assertEqual(await self.changes(), [(1, 4, False)])

    async def test_database_capture_fences_inflight_worker(self):
        await self.product(1, "one")
        await self.enable()
        await self.conn.execute("UPDATE products SET base_price=200 WHERE id=1")
        engine = create_async_engine(
            f"postgresql+asyncpg://torob_w3a_fixture:torob_w3a_fixture_password@127.0.0.1:{PORT}/torob_w3a_disposable"
        )
        self.addAsyncCleanup(engine.dispose)
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        async with sessions() as db, db.begin():
            batch = await claim_batch(db)
        self.assertIsNotNone(batch)
        await self.conn.execute("UPDATE products SET base_price=300 WHERE id=1")
        async with sessions() as db, db.begin():
            matched = await finalize_batch(db, batch, Outcome("accepted", "accepted"))
        self.assertEqual(matched, 0)
        self.assertEqual(await self.queue(), [(1, url("one"), 2, "pending", 0)])
        async with sessions() as db, db.begin():
            await db.execute(update(TorobDispatchGate).values(next_send_at=func.clock_timestamp()))
        async with sessions() as db, db.begin():
            second = await claim_batch(db)
        self.assertIsNotNone(second)
        async with sessions() as db, db.begin():
            self.assertEqual(await finalize_batch(db, second, Outcome("accepted", "accepted")), 1)
        self.assertEqual(await self.queue(), [(1, url("one"), 2, "accepted", 1)])
