"""PostgreSQL-only two-editor isolation for Canon D1 nav group publication.

This module never connects to a live DB by itself: the opt-in pytest conftest
fixture requires USE_POSTGRES_TESTS=1 and the caller's disposable local DB.
Both simulated editors hold separate PostgreSQL connections. We inspect
pg_stat_activity to prove a real advisory-lock wait, not a timing guess.
"""

import asyncio
import os

import pytest
from fastapi import HTTPException
from sqlalchemy import text

from app.schemas.cms import NavGroupReplaceItem, NavGroupReplaceRequest
from app.services.nav_groups_service import (
    list_nav_groups,
    nav_group_revision,
    replace_nav_groups,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("USE_POSTGRES_TESTS", "").lower() not in ("1", "true", "yes"),
    reason="requires opt-in disposable PostgreSQL",
)


def _session_factory():
    """Load the existing opt-in pytest session factory without a module-level import."""
    from conftest import TestingSessionLocal

    return TestingSessionLocal


@pytest.fixture
def guarded_local_database(request):
    """Reject any non-disposable target BEFORE conftest truncates test tables."""
    from app.core.config import settings

    assert settings.APP_ENV == "development"
    assert settings.KARZAR_DATA_PLANE == "development"
    assert settings.POSTGRES_SERVER == "127.0.0.1"
    assert settings.POSTGRES_DB == "karzar_qa_pg610"
    assert settings.POSTGRES_USER == "qa610"
    assert settings.POSTGRES_PORT not in (0, 5432, 55432)
    request.getfixturevalue("override_database")


def _payload(label: str, revision: str) -> NavGroupReplaceRequest:
    return NavGroupReplaceRequest(
        expected_revision=revision,
        groups=[
            NavGroupReplaceItem(
                slug="metrology",
                label=label,
                sort_order=0,
                is_enabled=True,
                highlight=True,
                root_category_ids=[1],
            )
        ],
    )


async def _current_state() -> tuple[str, list[str]]:
    async with _session_factory()() as session:
        rows = await list_nav_groups(session)
        result = nav_group_revision(rows), [row.label for row in rows]
        await session.rollback()
        return result


async def _pid(session) -> int:
    return int((await session.execute(text("SELECT pg_backend_pid()"))).scalar_one())


async def _wait_for_blocked_writer(pid: int, holder_pid: int) -> None:
    """Fail unless PostgreSQL itself reports this writer waiting on holder's lock."""
    for _ in range(100):
        async with _session_factory()() as observer:
            row = (await observer.execute(
                text(
                    "SELECT wait_event_type, wait_event, pg_blocking_pids(pid) AS blockers "
                    "FROM pg_stat_activity WHERE pid = :pid"
                ),
                {"pid": pid},
            )).one_or_none()
        if row and row.wait_event_type == "Lock" and row.wait_event == "advisory":
            assert holder_pid in row.blockers, (
                f"writer {pid} blocked by {row.blockers}, expected {holder_pid}"
            )
            return
        await asyncio.sleep(0.05)
    raise AssertionError("Second editor never waited on the PostgreSQL advisory lock")


async def _two_editor_scenario() -> None:
    initial_revision, initial_labels = await _current_state()
    assert initial_labels == []

    # Case 1: Editor A publishes; Editor B uses the SAME original revision.
    # The second writer must wait for A's COMMIT, then fail with 409.
    async with _session_factory()() as first, _session_factory()() as second:
        await replace_nav_groups(first, _payload("نسخه الف", initial_revision))
        holder = await _pid(first)
        waiter = await _pid(second)
        second_task = asyncio.create_task(
            replace_nav_groups(second, _payload("نسخه ب", initial_revision))
        )
        try:
            await _wait_for_blocked_writer(waiter, holder)
            assert not second_task.done()
            await first.commit()
            with pytest.raises(HTTPException) as caught:
                await asyncio.wait_for(second_task, timeout=8)
            assert caught.value.status_code == 409
            assert caught.value.detail["error_code"] == "CONFLICT"
        finally:
            if not second_task.done():
                second_task.cancel()
                await asyncio.gather(second_task, return_exceptions=True)
            await second.rollback()

    committed_revision, labels = await _current_state()
    assert labels == ["نسخه الف"]
    assert committed_revision != initial_revision

    # Case 2: Editor A holds the lock then ROLLS BACK.
    # B must unblock, see the unchanged revision and be able to COMMIT.
    async with _session_factory()() as first, _session_factory()() as second:
        await replace_nav_groups(first, _payload("ویرایش برگشتی", committed_revision))
        holder = await _pid(first)
        waiter = await _pid(second)
        second_task = asyncio.create_task(
            replace_nav_groups(second, _payload("نسخه نهایی ب", committed_revision))
        )
        try:
            await _wait_for_blocked_writer(waiter, holder)
            assert not second_task.done()
            await first.rollback()
            await asyncio.wait_for(second_task, timeout=8)
            await second.commit()
        finally:
            if not second_task.done():
                second_task.cancel()
                await asyncio.gather(second_task, return_exceptions=True)
            await second.rollback()

    final_revision, final_labels = await _current_state()
    assert final_labels == ["نسخه نهایی ب"]
    assert final_revision != committed_revision


def test_two_editors_are_serialized_with_commit_and_rollback(
    guarded_local_database,
) -> None:
    asyncio.run(_two_editor_scenario())
