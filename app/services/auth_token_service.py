"""Refresh token issuance, rotation, and revocation."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.core.config import settings
from app.core.permissions import is_role_enabled
from app.core.security import create_access_token, create_refresh_token, hash_token
from app.crud import platform as crud_platform
from app.db.models.user import User


async def lock_auth_user(db: AsyncSession, criterion: ColumnElement[bool]) -> User | None:
    """Serialize session mutations on the user row until transaction end."""
    result = await db.execute(
        select(User)
        .where(criterion, User.deleted_at.is_(None))
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    return result.scalars().first()


def _refresh_expires_at() -> datetime:
    return datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


async def issue_auth_tokens(db: AsyncSession, user: User) -> dict[str, str | int]:
    # Caller must hold the user row lock (or have inserted the user in this transaction).
    if not is_role_enabled(user.role):
        raise ValueError("Role is not enabled")
    access_token = create_access_token(
        subject=user.phone_number,
        token_version=user.token_version,
    )
    refresh_plain = create_refresh_token()
    await crud_platform.store_refresh_token(
        db,
        user_id=user.id,
        token_hash=hash_token(refresh_plain),
        expires_at=_refresh_expires_at(),
    )
    return {
        "access_token": access_token,
        "refresh_token": refresh_plain,
        "token_type": "bearer",
        "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


async def rotate_refresh_token(
    db: AsyncSession,
    user: User,
    refresh_plain: str,
) -> dict[str, str | int]:
    if not is_role_enabled(user.role):
        raise ValueError("Role is not enabled")
    # Recheck after acquiring the user lock: the initial endpoint lookup
    # only identifies the subject and may predate a concurrent revocation.
    row = await crud_platform.get_valid_refresh_token(db, hash_token(refresh_plain))
    if row is None or row.user_id != user.id:
        raise ValueError("Invalid or expired refresh token")

    await crud_platform.revoke_refresh_token(db, row)
    return await issue_auth_tokens(db, user)


async def logout_user(db: AsyncSession, user: User) -> None:
    # Caller must hold the same user row lock used by issuance and rotation.
    user.token_version += 1
    await crud_platform.revoke_all_refresh_tokens_for_user(db, user.id)
    await db.flush()
