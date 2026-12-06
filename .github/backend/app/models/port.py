"""PON ports."""
from __future__ import annotations
import datetime as dt

from sqlalchemy import String, Integer, Float, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Port(Base):
    __tablename__ = "ports"
    __table_args__ = (UniqueConstraint("olt_id", "slot_index", "idx", name="uq_port_olt_slot_idx"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    olt_id: Mapped[int] = mapped_column(ForeignKey("olts.id", ondelete="CASCADE"))
    slot_index: Mapped[int] = mapped_column(Integer)
    idx: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(64))
    mode: Mapped[str] = mapped_column(String(16), default="GPON")    # GPON | EPON

    state: Mapped[str] = mapped_column(String(16), default="up")      # up|down|empty
    admin_state: Mapped[str] = mapped_column(String(16), default="up")

    tx_dbm: Mapped[float | None] = mapped_column(Float, nullable=True)
    rx_dbm: Mapped[float | None] = mapped_column(Float, nullable=True)
    distance_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    util_pct: Mapped[float] = mapped_column(Float, default=0.0)
    onu_count: Mapped[int] = mapped_column(Integer, default=0)

    last_polled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    threshold: Mapped["PortThreshold | None"] = relationship(
        back_populates="port", cascade="all, delete-orphan", uselist=False
    )


class PortThreshold(Base):
    __tablename__ = "port_thresholds"
    port_id: Mapped[int] = mapped_column(
        ForeignKey("ports.id", ondelete="CASCADE"), primary_key=True,
    )
    rx_warn_dbm: Mapped[float] = mapped_column(Float, default=-27.0)
    rx_fail_dbm: Mapped[float] = mapped_column(Float, default=-30.0)
    tx_warn_dbm: Mapped[float] = mapped_column(Float, default=3.5)
    onu_low_warn: Mapped[int] = mapped_column(Integer, default=0)    # 0=disabled
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), default=dt.datetime.utcnow,
    )
    port: Mapped[Port] = relationship(back_populates="threshold")
