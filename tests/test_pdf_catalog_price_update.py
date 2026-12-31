"""Offline gate regressions. Real isolated Category A rehearsal is separate."""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from scripts import pdf_catalog_price_update as job

PDF_NAME = "synthetic.pdf"
PDF_SHA = "a" * 64


def fixture(row_id=1):
    return {"id": row_id, "sku": "AST-SYNTHETIC", "brand_id": 13, "category_id": 2,
            "name": "Synthetic", "slug": "synthetic", "manufacturer_code": "SYNTHETIC",
            "source_url": "", "source_nested_url": "",
            "source_nested_source_url": "", "provenance_url": "", "base_price": "2000.00",
            "original_price": None, "is_active": True, "is_available": True,
            "deleted_at": None, "updated_at": "2026-01-01 00:00:00+00",
            "stable_hash": "unchanged", "safe_mapping": False, "mapping_hash": None,
            "last_price_log_id": 2, "last_change_log_id": 6}


def updated(before, price="1000.00"):
    return {**before, "base_price": price, "updated_at": "2026-01-01 00:00:01+00",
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


def target_row(**overrides):
    row = {
        "product_id": "1", "brand_id": "13", "sku": "AST-SYNTHETIC", "slug": "synthetic",
        "name": "Synthetic", "manufacturer_code": "SYNTHETIC", "category_id": "2",
        "is_active": "t", "is_available": "t", "source": PDF_NAME, "source_sha256": PDF_SHA,
        "source_currency": "IRR", "old_price_toman": "2000", "pdf_list_rial": "10000",
        "new_price_toman": "1000", "original_price_toman": "",
        "updated_at": "2026-01-01 00:00:00+00",
        "approval_rule": "LIST_RIAL_DIV_10_NO_CASH_DISCOUNT_INCLUDES_DECREASES",
    }
    row.update(overrides)
    return row


def write_inputs(tmp, row=None, profile_extra=None, manifest_extra=None):
    row = row or target_row()
    manifest = {
        "task": job.TASK,
        "input_candidates_sha256": job.INPUT_CANDIDATES_SHA256,
        "excluded_ids": ["5877", "5878"],
        "source_pdf_sha256": {PDF_NAME: PDF_SHA},
        "targets": [row],
    }
    if manifest_extra:
        manifest.update(manifest_extra)
    manifest_path = Path(tmp) / "manifest.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    profile = {
        "version": 1,
        "task": job.TASK,
        "ticket": job.TICKET,
        "target_count": 1,
        "priced_count": 1,
        "input_candidates_sha256": job.INPUT_CANDIDATES_SHA256,
        "excluded_ids": ["5877", "5878"],
        "allowed_brand_ids": sorted(job.ALLOWED_BRANDS),
        "source_pdf_sha256": {PDF_NAME: PDF_SHA},
        "manifest_sha256": job.sha(manifest_path),
        "runtime_source_sha256": {path: "b" * 64 for path in job.SOURCE_PATHS},
        "live_revision": "c" * 40,
        "live_image": "sha256:" + ("d" * 64),
        "live_db_identity": [job.LIVE_DB, job.LIVE_DB, "torob04rec01", "1", "on"],
        "live_compose_root": "/opt/karzar/Karzar",
    }
    if profile_extra:
        profile.update(profile_extra)
    profile_path = Path(tmp) / "profile.json"
    profile_path.write_text(json.dumps(profile), encoding="utf-8")
    return SimpleNamespace(profile=profile_path, profile_sha256=job.sha(profile_path),
                           manifest=manifest_path)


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
                               ("is_available", False), ("last_change_log_id", 8),
                               ("last_price_log_id", 6), ("base_price", "1")):
                with self.assertRaises(RuntimeError, msg=key):
                    job.postcheck(before, {**after, key: value}, "1000")
            restored = {**after, "base_price": "2000.00", "updated_at": "2026-01-01 00:00:02+00",
                        "last_price_log_id": 9, "last_change_log_id": 9}
            job.postcheck(after, restored, "2000")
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

    def test_decrease_and_rial_binding(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = write_inputs(tmp)
            with patch.object(job, "TARGET_COUNT", 1), patch.object(
                    job, "APPROVED_MANIFEST_SHA256", job.sha(args.manifest)):
                _, _, targets = job.load_inputs(args)
            self.assertEqual(targets[1]["new_price_toman"], "1000")
            self.assertLess(job.money(targets[1]["new_price_toman"]), job.money(targets[1]["old_price_toman"]))

    def test_rejects_excluded_identity_and_cash_discount(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = write_inputs(tmp, target_row(product_id="5877"))
            with patch.object(job, "TARGET_COUNT", 1), patch.object(
                    job, "APPROVED_MANIFEST_SHA256", job.sha(args.manifest)):
                with self.assertRaises(RuntimeError):
                    job.load_inputs(args)
        with tempfile.TemporaryDirectory() as tmp:
            args = write_inputs(tmp, target_row(new_price_toman="900", pdf_list_rial="10000"))
            with patch.object(job, "TARGET_COUNT", 1), patch.object(
                    job, "APPROVED_MANIFEST_SHA256", job.sha(args.manifest)):
                with self.assertRaises(RuntimeError):
                    job.load_inputs(args)
        with tempfile.TemporaryDirectory() as tmp:
            args = write_inputs(tmp, target_row(brand_id="99"))
            with patch.object(job, "TARGET_COUNT", 1), patch.object(
                    job, "APPROVED_MANIFEST_SHA256", job.sha(args.manifest)):
                with self.assertRaises(RuntimeError):
                    job.load_inputs(args)

    def test_rejects_self_consistent_unapproved_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            args = write_inputs(tmp, target_row(sku="AST-ALTERNATE", slug="alternate"))
            profile = json.loads(args.profile.read_text())
            self.assertEqual(profile["manifest_sha256"], job.sha(args.manifest))
            self.assertEqual(args.profile_sha256, job.sha(args.profile))
            self.assertNotEqual(job.sha(args.manifest), job.APPROVED_MANIFEST_SHA256)
            with patch.object(job, "TARGET_COUNT", 1), self.assertRaises(RuntimeError):
                job.load_inputs(args)

    def test_baseline_identity_and_unavailable_flag(self):
        row = target_row(is_available="f")
        live = {**fixture(), "is_available": False, "base_price": "2000"}
        self.assertEqual(job.baseline_diff(row, live), [])
        drifted = {**live, "sku": "OTHER"}
        self.assertIn("sku", job.baseline_diff(row, drifted))
        priced = {**live, "base_price": "1"}
        self.assertIn("base_price", job.baseline_diff(row, priced))


if __name__ == "__main__":
    unittest.main()
