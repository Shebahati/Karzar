"""Offline gate regressions. Real isolated Category A rehearsal is separate."""
from __future__ import annotations

import copy
import json
import unittest
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from scripts import zcc_price_update as job


def fixture(row_id=1):
    return {"id": row_id, "sku": "ZCC-SYNTHETIC", "brand_id": 1, "category_id": 2,
            "name": "Synthetic", "slug": "synthetic", "manufacturer_code": "SYNTHETIC",
            "source_url": "https://zcc.ir/product/synthetic/", "source_nested_url": "",
            "source_nested_source_url": "", "provenance_url": "", "base_price": None,
            "original_price": None, "is_active": True, "is_available": False,
            "deleted_at": None, "updated_at": "2026-01-01 00:00:00+00",
            "stable_hash": "unchanged", "safe_mapping": False, "mapping_hash": None,
            "last_price_log_id": 2, "last_change_log_id": 6}


def updated(before):
    return {**before, "base_price": "1000.00", "updated_at": "2026-01-01 00:00:01+00",
            "last_price_log_id": 7, "last_change_log_id": 7}


def container_fixture(service):
    is_api = service == "app"
    env = {"POSTGRES_DB": job.STAGING_DB, "POSTGRES_USER": job.STAGING_DB}
    if is_api:
        env.update(KARZAR_DATA_PLANE="catalog_staging", KARZAR_MEDIA_PLANE="catalog_staging",
                   POSTGRES_SERVER="db", HESABFA_ENABLED="false", POSTEX_ENABLED="false",
                   PURCHASE_CHECKOUT_ENABLED="false", DISABLE_BACKGROUND_WORKERS="1",
                   PAYMENT_PROVIDER="mock")
    return {"Name": f"/isolated-{service}", "Id": service,
            "Config": {"Env": [f"{k}={v}" for k, v in env.items()],
                       "Labels": {"com.docker.compose.project": job.STAGING_PROJECT,
                                  "com.docker.compose.service": service}},
            "NetworkSettings": {"Networks": {"karzar_catalog_staging_net": {}},
                                "Ports": {"8000/tcp": [{"HostIp": "127.0.0.1", "HostPort": "8010"}]}},
            "Mounts": [{"Destination": "/app/data/uploads" if is_api else "/var/lib/postgresql/data",
                        "Type": "volume",
                        "Name": "karzar_catalog_staging_uploads" if is_api else "karzar_catalog_staging_postgres_data"}]}


class GateTest(unittest.TestCase):
    def test_exact_snapshot_and_truncation(self):
        rows = [fixture(1), fixture(2)]
        raw = "\n".join(json.dumps({"total": 2, "row": r}) for r in rows)
        self.assertEqual(len(job.parse_snapshot(raw)), 2)
        for bad in (raw.splitlines()[0], raw[:-1], "\n".join([raw.splitlines()[0]] * 2)):
            with self.assertRaises((RuntimeError, ValueError)):
                job.parse_snapshot(bad)

    def test_prices_only_and_mapping_drift(self):
        for before in (fixture(), {**fixture(), "safe_mapping": True, "mapping_hash": "existing"}):
            after = updated(before)
            job.postcheck(before, after, "1000")
            for key, value in (("mapping_hash", "changed"), ("stable_hash", "changed"),
                               ("is_available", True), ("last_change_log_id", 8),
                               ("last_price_log_id", 6), ("base_price", "1")):
                with self.assertRaises(RuntimeError, msg=key):
                    job.postcheck(before, {**after, key: value}, "1000")
            restored = {**after, "base_price": None, "updated_at": "2026-01-01 00:00:02+00",
                        "last_price_log_id": 9, "last_change_log_id": 9}
            job.postcheck(after, restored, None)
            job.require_restored({1: before}, {1: restored}, {1})

    def test_full_scope_guard(self):
        a, b = fixture(1), fixture(2)
        job.full_verify({1: a, 2: b}, {1: updated(a), 2: b}, {1: updated(a)})
        with self.assertRaises(RuntimeError):
            job.full_verify({1: a, 2: b}, {1: updated(a), 2: {**b, "base_price": "1"}},
                            {1: updated(a)})
        with self.assertRaises(RuntimeError):
            job.full_verify({1: a, 2: b}, {1: updated(a)}, {1: updated(a)})

    def test_isolation_negatives(self):
        api, db = container_fixture("app"), container_fixture("db")
        p = {"live_db_identity": [job.LIVE_DB]}
        job.isolation_guard(api, db, p)
        for key, value in (("HESABFA_ENABLED", "true"), ("KARZAR_DATA_PLANE", "live"),
                           ("POSTGRES_DB", job.LIVE_DB), ("DISABLE_BACKGROUND_WORKERS", "0")):
            altered = copy.deepcopy(api)
            altered["Config"]["Env"] = [s for s in altered["Config"]["Env"] if not s.startswith(key + "=")]
            altered["Config"]["Env"].append(f"{key}={value}")
            with self.assertRaises(RuntimeError, msg=key):
                job.isolation_guard(altered, db, p)
        for altered in ({**api, "Name": "/lathe_api"},
                        {**api, "NetworkSettings": {"Networks": {"live": {}}, "Ports": {}}},
                        {**api, "Mounts": [{"Destination": "/app/data/uploads", "Type": "volume",
                                           "Name": "karzar_uploads"}]}):
            with self.assertRaises(RuntimeError):
                job.isolation_guard(altered, db, p)

    def test_freshness_and_canonical(self):
        job.fresh({"source_ended_utc": (datetime.now(UTC) - timedelta(hours=1)).isoformat()})
        with self.assertRaises(RuntimeError):
            job.fresh({"source_ended_utc": (datetime.now(UTC) - timedelta(hours=25)).isoformat()})
        self.assertEqual(job.canonical_url("https://zcc.ir/product/example/"), "https://zcc.ir/product/example/")
        self.assertEqual(job.canonical_url("https://evil.example/product/example/"), "")

    def test_destination_is_explicit_and_exact(self):
        live = "https://api.karzartools.com/api/v1"
        self.assertEqual(job.resolve_destination("catalog_staging", None), job.LOCAL_API)
        self.assertEqual(job.resolve_destination("catalog_staging", job.LOCAL_API), job.LOCAL_API)
        self.assertEqual(job.resolve_destination("live", live), live)
        for bad in (None, "", job.LOCAL_API, "http://api.karzartools.com/api/v1",
                    "https://api.karzartools.com.example/api/v1", live + "?x=1",
                    live + "#x", live + "/", " " + live, "https://user@api.karzartools.com/api/v1"):
            with self.assertRaises(RuntimeError, msg=str(bad)):
                job.resolve_destination("live", bad)
        with self.assertRaises(RuntimeError):
            job.resolve_destination("catalog_staging", live)
        with self.assertRaises(RuntimeError):
            job.resolve_destination("unknown", live)

    def test_no_put_on_concurrent_drift(self):
        before = fixture()
        with patch.object(job.Runtime, "snapshot", return_value={1: {**before, "base_price": "1"}}):
            rt = object.__new__(job.Runtime)
            with self.assertRaises(RuntimeError), patch.object(job.Api, "change") as change:
                job.mutate(rt, object.__new__(job.Api), 1, before, "1000", None)
                change.assert_not_called()


if __name__ == "__main__":
    unittest.main()
