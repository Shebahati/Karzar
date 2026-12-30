"""Gating and lifespan checks without network or database."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.core.config import settings
from app.services.torob.dispatcher import dispatch_configured_once
from app.services.torob.gates import worker_blocker
from app.services.torob.reconcile import reconcile_configured_once
from app.services.torob.worker import _run
from pydantic import SecretStr


def test_worker_gate_requires_all_flags_origin_and_token(monkeypatch):
    for name in ("TOROB_WORKER_ENABLED", "TOROB_API_ENABLED", "TOROB_WEBHOOK_ENABLED"):
        monkeypatch.setattr(settings, name, True)
    monkeypatch.setattr(settings, "TOROB_PUBLIC_SITE_ORIGIN", "https://www.karzartools.com")
    monkeypatch.setattr(settings, "TOROB_WEBHOOK_TOKEN", SecretStr("synthetic-token"))
    assert worker_blocker() is None
    for name in ("TOROB_WORKER_ENABLED", "TOROB_API_ENABLED", "TOROB_WEBHOOK_ENABLED"):
        monkeypatch.setattr(settings, name, False)
        assert worker_blocker() == "disabled"
        monkeypatch.setattr(settings, name, True)
    monkeypatch.setattr(settings, "TOROB_PUBLIC_SITE_ORIGIN", "https://other.invalid")
    assert worker_blocker() == "origin_mismatch"
    monkeypatch.setattr(settings, "TOROB_PUBLIC_SITE_ORIGIN", "https://www.karzartools.com")
    for bad in (None, SecretStr(""), SecretStr("unsafe token"), SecretStr("x\ny")):
        monkeypatch.setattr(settings, "TOROB_WEBHOOK_TOKEN", bad)
        assert worker_blocker() == "missing_or_invalid_credential"


@pytest.mark.asyncio
async def test_disabled_never_opens_session(monkeypatch):
    monkeypatch.setattr(settings, "TOROB_WORKER_ENABLED", False)

    def forbidden():
        raise AssertionError("disabled worker must not open a DB session")

    assert (await dispatch_configured_once(forbidden)).result == "disabled"
    assert (await reconcile_configured_once(forbidden)).result == "disabled"


@pytest.mark.asyncio
async def test_worker_stops_cleanly():
    stop = asyncio.Event()
    calls = []

    async def cycle():
        calls.append(1)
        stop.set()
        return SimpleNamespace(result="batch")

    await _run(stop, "reconcile", cycle)
    assert calls == [1]


@pytest.mark.asyncio
@pytest.mark.parametrize("enabled,global_disabled,expected", [(False, False, 0), (True, False, 2), (True, True, 0)])
async def test_lifespan_wiring(monkeypatch, enabled, global_disabled, expected):
    import app.main as main

    monkeypatch.setattr(main, "bootstrap_super_admin", AsyncMock())
    monkeypatch.setattr(main, "bootstrap_catalog_seed", AsyncMock())
    monkeypatch.setattr(settings, "TOROB_WORKER_ENABLED", enabled)
    monkeypatch.setenv("DISABLE_BACKGROUND_WORKERS", "1" if global_disabled else "0")
    started = []

    async def idle(stop):
        await stop.wait()

    async def torob_worker(stop):
        started.append(1)
        await stop.wait()

    for name in ("_order_expiry_worker", "_sep_verify_retry_worker", "_postex_booking_worker", "_postex_tracking_worker"):
        monkeypatch.setattr(main, name, idle)
    monkeypatch.setattr(main, "run_dispatch_worker", torob_worker)
    monkeypatch.setattr(main, "run_reconcile_worker", torob_worker)
    async with main.lifespan(main.app):
        await asyncio.sleep(0)
        assert len(started) == expected
