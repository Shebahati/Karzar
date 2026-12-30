"""Durable Torob webhook notifications, independent of product row lifetime."""

from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.models.base import Base


class TorobOutbox(Base):
    __tablename__ = "torob_outbox"
    __table_args__ = (
        UniqueConstraint("product_id", "page_url", name="uq_torob_outbox_product_url"),
        CheckConstraint("product_id > 0 AND revision > 0 AND attempts >= 0", name="ck_torob_outbox_counters"),
        CheckConstraint("status IN ('pending','leased','accepted','dead')", name="ck_torob_outbox_status"),
        CheckConstraint(
            "(status = 'leased' AND lease_token IS NOT NULL AND lease_until IS NOT NULL) OR "
            "(status <> 'leased' AND lease_token IS NULL AND lease_until IS NULL)",
            name="ck_torob_outbox_lease",
        ),
        Index("ix_torob_outbox_due", "status", "next_attempt_at", "id"),
        Index("ix_torob_outbox_lease_until", "status", "lease_until"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    # No FK: deletion notifications must survive removal of a product.
    product_id: Mapped[int] = mapped_column(Integer, nullable=False)
    page_url: Mapped[str] = mapped_column(String(1500), nullable=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="1")
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lease_token: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(64))


class TorobDispatchGate(Base):
    """Single shop-wide gate for all dispatcher processes."""

    __tablename__ = "torob_dispatch_gate"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_torob_dispatch_gate_singleton"),
        CheckConstraint(
            "(lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="ck_torob_dispatch_gate_lease",
        ),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    next_send_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    lease_token: Mapped[str | None] = mapped_column(String(36))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paused_reason: Mapped[str | None] = mapped_column(String(64))


class TorobCaptureControl(Base):
    """Database-local switch; always disabled on migration."""

    __tablename__ = "torob_capture_control"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_torob_capture_control_singleton"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class TorobProductChange(Base):
    """Latest catalog source change, independent of notification delivery."""

    __tablename__ = "torob_product_change"
    __table_args__ = (
        CheckConstraint("revision > 0", name="ck_torob_product_change_revision"),
    )
    product_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    revision: Mapped[int] = mapped_column(BigInteger, nullable=False, server_default="1")
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    invalid_source_url: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=false())


class TorobReconcileState(Base):
    """Shop-wide keyset cursor and next full sweep deadline."""

    __tablename__ = "torob_reconcile_state"
    __table_args__ = (
        CheckConstraint("id = 1 AND cursor >= 0", name="ck_torob_reconcile_state_singleton"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    cursor: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    next_scan_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    last_completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class TorobReconcileSnapshot(Base):
    """Last observed eligible public payload (hash only), independent of product lifetime."""

    __tablename__ = "torob_reconcile_snapshot"
    __table_args__ = (
        CheckConstraint("product_id > 0 AND length(fingerprint) = 64", name="ck_torob_reconcile_snapshot_valid"),
    )
    product_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    slug: Mapped[str] = mapped_column(String(255), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
