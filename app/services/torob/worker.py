"""FastAPI-lifespan workers; default off, database-coordinated across processes."""

import asyncio
from collections.abc import Awaitable, Callable

from app.core.config import settings
from app.core.logging import get_logger
from app.db.database import async_session_maker
from app.services.torob.dispatcher import dispatch_configured_once
from app.services.torob.reconcile import reconcile_configured_once

logger = get_logger(__name__)


async def _run(stop_event: asyncio.Event, name: str, cycle: Callable[[], Awaitable]) -> None:
    last_status = None
    while not stop_event.is_set():
        delay = settings.TOROB_WORKER_POLL_SECONDS
        try:
            report = await cycle()
            status = report.result
            if status != last_status and status not in {"idle_or_paused", "not_due", "batch", "busy_or_missing"}:
                logger.info("Torob %s status=%s", name, status)
            last_status = status
            if status in {"disabled", "origin_mismatch", "missing_or_invalid_credential", "capture_disabled"}:
                delay = max(15.0, delay)
            elif name == "reconcile" and status in {"not_due", "complete"}:
                delay = max(30.0, delay)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # Never log DB parameters, product content, token, or response bodies.
            logger.warning("Torob %s failed; retrying (%s)", name, type(exc).__name__)
            delay = max(5.0, delay)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=delay)
        except TimeoutError:
            pass


async def run_dispatch_worker(stop_event: asyncio.Event) -> None:
    await _run(stop_event, "dispatch", lambda: dispatch_configured_once(async_session_maker))


async def run_reconcile_worker(stop_event: asyncio.Event) -> None:
    await _run(stop_event, "reconcile", lambda: reconcile_configured_once(async_session_maker))
