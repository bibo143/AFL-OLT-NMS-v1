"""ONU/ONT CPE."""
from __future__ import annotations
import datetime as dt

from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ONU(Base):
    __tablename__ = "onus"
    __table_args__ = (
        # Same serial cannot be repeated twice across the fleet; if you have multiple OLTs,
        # consider adding a port+serial unique constraint instead.
        UniqueConstraint("port_id", "serial", name="uq_onu_port_serial"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    port_id: Mapped[int] = mapped_column(ForeignKey("ports.id", ondelete="CASCADE"))
    onu_index: Mapped[int] = mapped_column(Integer)        # 1..128 on a PON port

    serial: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(128))
    description: Mapped[str | None] = mapped_column(String(255))
    vendor: Mapped[str | None] = mapped_column(String(64))
    model: Mapped[str | None] = mapped_column(String(64))
    sw_version: Mapped[str | None] = mapped_column(String(64))

    rx_dbm: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="online")  # online|offline|degraded
    up_mbps: Mapped[float] = mapped_column(Float, default=0)
    down_mbps: Mapped[float] = mapped_column(Float, default=0)

    last_polled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    online_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
