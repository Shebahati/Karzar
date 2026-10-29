"""Merge AST execution journal head with Hero Studio head (SEV1 reconciliation).

Revision ID: g9h0i1j2k3l4
Revises: f2a3b4c5d6e7, d2e3f4a5b6c7

Live plane may reach `d2e3f4a5b6c7` before Hero tables exist; CI/disposable DBs may
reach `f2a3b4c5d6e7` before AST table exists. This empty merge preserves both
revision bodies unchanged and yields a single Alembic head.
"""

from __future__ import annotations

from collections.abc import Sequence

revision: str = "g9h0i1j2k3l4"
down_revision: str | tuple[str, str] = ("f2a3b4c5d6e7", "d2e3f4a5b6c7")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
