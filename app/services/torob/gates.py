"""Explicit, fail-closed worker activation checks."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models.torob import TorobCaptureControl
from app.services.torob.contract import public_origin

CAPTURE_ORIGIN = "https://www.karzartools.com"


def worker_blocker() -> str | None:
    if not (settings.TOROB_WORKER_ENABLED and settings.TOROB_API_ENABLED and settings.TOROB_WEBHOOK_ENABLED):
        return "disabled"
    try:
        if public_origin(settings.TOROB_PUBLIC_SITE_ORIGIN) != CAPTURE_ORIGIN:
            return "origin_mismatch"
    except ValueError:
        return "origin_mismatch"
    secret = settings.TOROB_WEBHOOK_TOKEN
    token = secret.get_secret_value() if secret is not None else ""
    if not token or len(token) > 8192 or not token.isascii() or any(ord(c) < 33 or ord(c) == 127 for c in token):
        return "missing_or_invalid_credential"
    return None


async def capture_enabled(db: AsyncSession) -> bool:
    # Share-lock only for this short transaction. Missing/disabled row is closed.
    return (await db.scalar(
        select(TorobCaptureControl.enabled).where(TorobCaptureControl.id == 1).with_for_update(read=True)
    )) is True
