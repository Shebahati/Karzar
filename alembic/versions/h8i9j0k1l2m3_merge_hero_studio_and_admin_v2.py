"""Merge Hero Studio and Admin V2 Alembic branches.

Revision ID: h8i9j0k1l2m3
Revises: f2a3b4c5d6e7, f6e5d4c3b2a1
Create Date: 2026-10-27 18:30:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "h8i9j0k1l2m3"
down_revision: str | Sequence[str] | None = ("f2a3b4c5d6e7", "f6e5d4c3b2a1")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
