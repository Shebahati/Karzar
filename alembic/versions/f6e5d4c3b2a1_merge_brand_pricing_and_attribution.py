"""Merge brand bulk pricing and order attribution branches.

Revision ID: f6e5d4c3b2a1
Revises: a1b2c3d4e5f6, c3d4e5f6a7b8
Create Date: 2026-10-25 14:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "f6e5d4c3b2a1"
down_revision: str | Sequence[str] | None = ("a1b2c3d4e5f6", "c3d4e5f6a7b8")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
