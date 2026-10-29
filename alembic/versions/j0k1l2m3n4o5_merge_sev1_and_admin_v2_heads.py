"""Merge SEV1 AST+Hero head with Admin V2 integration head (post PR #563).

Revision ID: j0k1l2m3n4o5
Revises: g9h0i1j2k3l4, h8i9j0k1l2m3

PR #564 introduced ``g9h0i1j2k3l4`` (``f2a3b4c5d6e7`` + ``d2e3f4a5b6c7``).
PR #563 merged ``h8i9j0k1l2m3`` (``f2a3b4c5d6e7`` + ``f6e5d4c3b2a1``).
This empty merge preserves all parent revision bodies and yields one Alembic head.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "j0k1l2m3n4o5"
down_revision: str | Sequence[str] | None = ("g9h0i1j2k3l4", "h8i9j0k1l2m3")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
