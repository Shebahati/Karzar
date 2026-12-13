"""Session writes serialize on the same user row as staff status changes."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from app.api.endpoints import auth
from app.core.security import hash_token
from app.crud import platform as crud_platform
from app.db.models.user import User, UserRole
from app.schemas.auth import RefreshTokenRequest
from app.services.auth_token_service import issue_auth_tokens, lock_auth_user, logout_user
from fastapi import HTTPException, Response
from sqlalchemy.dialects import postgresql

from tests.conftest import USE_POSTGRES_TESTS, TestingSessionLocal


def test_user_lock_query_reloads_identity():
    async def run():
        db = AsyncMock()
        result = Mock()
        result.scalars.return_value.first.return_value = None
        db.execute.return_value = result
        await lock_auth_user(db, User.id == 1)
        stmt = db.execute.await_args.args[0]
        sql = str(stmt.compile(dialect=postgresql.dialect()))
        assert "FOR UPDATE" in sql
        assert "deleted_at IS NULL" in sql
        assert stmt.get_execution_options()["populate_existing"] is True

    asyncio.run(run())


def test_stale_authenticated_session_cannot_change_password_or_logout(monkeypatch):
    user = SimpleNamespace(id=1, token_version=0, role=UserRole.B2C_CUSTOMER, is_active=True)

    async def refresh_in_place(db, criterion):
        user.token_version = 1
        return user

    monkeypatch.setattr(auth, "lock_auth_user", refresh_in_place)
    with pytest.raises(HTTPException) as caught:
        asyncio.run(auth._lock_authenticated_user(AsyncMock(), user))
    assert caught.value.status_code == 401


@pytest.mark.skipif(not USE_POSTGRES_TESTS, reason="Requires PostgreSQL row locks")
@pytest.mark.parametrize("revoke_first", [False, True])
def test_refresh_serializes_with_rotation_and_revocation(override_database, monkeypatch, revoke_first):
    async def run():
        async with TestingSessionLocal() as seed:
            user = User(
                phone_number="09127773492",
                hashed_password="unused",
                role=UserRole.B2C_CUSTOMER,
                is_active=True,
            )
            seed.add(user)
            await seed.flush()
            user_id = user.id
            tokens = await issue_auth_tokens(seed, user)
            await seed.commit()
        plain = tokens["refresh_token"]
        payload = RefreshTokenRequest(refresh_token=plain)

        # Hold the user lock while a second transaction sees the original token.
        lock_attempted = asyncio.Event()
        original_lock = auth.lock_auth_user

        async def observed_lock(db, criterion):
            lock_attempted.set()
            return await original_lock(db, criterion)

        monkeypatch.setattr(auth, "lock_auth_user", observed_lock)
        async with TestingSessionLocal() as first, TestingSessionLocal() as second:
            locked_user = await lock_auth_user(first, User.id == user_id)
            assert locked_user is not None
            pending = asyncio.create_task(
                auth.refresh_token(Response(), db=second, refresh_cookie=None, payload=payload)
            )
            try:
                await asyncio.wait_for(lock_attempted.wait(), timeout=10)
                if revoke_first:
                    locked_user.is_active = False
                    await logout_user(first, locked_user)
                else:
                    await auth.rotate_refresh_token(first, locked_user, plain)
                await first.commit()
                with pytest.raises(HTTPException) as caught:
                    await asyncio.wait_for(pending, timeout=10)
                assert caught.value.status_code == 401
            finally:
                if not pending.done():
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)

        async with TestingSessionLocal() as check:
            assert await crud_platform.get_valid_refresh_token(check, hash_token(plain)) is None

    asyncio.run(run())
