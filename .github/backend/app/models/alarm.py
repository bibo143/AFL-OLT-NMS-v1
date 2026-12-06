"""Alarms/events."""
from __future__ import annotations
import datetime as dt

from sqlalchemy import String, Text, Integer, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


ALARM_STATES = ("active", "acknowledged", "cleared")
ALARM_SEVERITIES = ("critical", "major", "minor", "warning", "info")


class Alarm(Base):
    __tablename__ = "alarms"
    __table_args__ = (
        Index("ix_alarm_state_time", "state", "created_at"),
        Index("ix_alarm_olt_state", "olt_id", "state"),
        Index("ix_alarm_sev_state", "severity", "state"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=dt.datetime.utcnow, onupdate=dt.datetime.utcnow,
    )
    cleared_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))

    severity: Mapped[str] = mapped_column(String(16))
    state: Mapped[str] = mapped_column(String(16), default="active")
    type: Mapped[str] = mapped_column(String(64))
    message: Mapped[str] = mapped_column(Text)

    olt_id: Mapped[int | None] = mapped_column(ForeignKey("olts.id", ondelete="SET NULL"), nullable=True)
    olt_name: Mapped[str | None] = mapped_column(String(64))
    object_kind: Mapped[str | None] = mapped_column(String(32))
    object_ref: Mapped[str | None] = mapped_column(String(128))
    object_label: Mapped[str | None] = mapped_column(String(255))

    ack_by: Mapped[str | None] = mapped_column(String(64))
    clr_by: Mapped[str | None] = mapped_column(String(64))
    occurrences: Mapped[int] = mapped_column(Integer, default=1)

    # Map DB-level FK cascades manually: an alarm may reference an olt or specific port/onu
    # using object_kind ('olt', 'port', 'onu', 'link') and object_ref is e.g. 'port:42'.
