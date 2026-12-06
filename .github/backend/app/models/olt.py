"""OLT chassis / slot model."""
from __future__ import annotations
import datetime as dt

from sqlalchemy import String, Integer, Boolean, DateTime, ForeignKey, UniqueConstraint, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class OLT(Base):
    __tablename__ = "olts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)
    site: Mapped[str | None] = mapped_column(String(128))
    vendor: Mapped[str] = mapped_column(String(64), default="VSOL")
    model: Mapped[str] = mapped_column(String(64), default="Mini 1600D")
    sw_version: Mapped[str | None] = mapped_column(String(64))
    ip: Mapped[str] = mapped_column(String(64))

    # Management access
    snmp_community: Mapped[str] = mapped_column(String(64), default="public")
    snmp_version: Mapped[str] = mapped_column(String(8), default="2c")  # 2c or 3
    snmp_port: Mapped[int] = mapped_column(Integer, default=161)
    snmp_user: Mapped[str | None] = mapped_column(String(64))
    snmp_auth_key: Mapped[str | None] = mapped_column(String(255))
    snmp_priv_key: Mapped[str | None] = mapped_column(String(255))

    telnet_port: Mapped[int | None] = mapped_column(Integer, default=23)
    ssh_port: Mapped[int | None] = mapped_column(Integer, default=22)
    management_user: Mapped[str | None] = mapped_column(String(64))
    # NOTE: credentials are encrypted at rest using app.core.crypto via db hook
    management_password_enc: Mapped[str | None] = mapped_column(String(512))

    uplink_gbps: Mapped[float] = mapped_column(default=10.0)

    # Poll control
    poll_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    last_polled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(16))  # up|down|error
    last_error: Mapped[str | None] = mapped_column(String(255))

    extra: Mapped[dict | None] = mapped_column(JSON, default=dict)

    slots: Mapped[list["OLTSlot"]] = relationship(
        back_populates="olt", cascade="all, delete-orphan",
        order_by="OLTSlot.index",
    )


class OLTSlot(Base):
    __tablename__ = "olt_slots"
    __table_args__ = (UniqueConstraint("olt_id", "index", name="uq_olt_slot_idx"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    olt_id: Mapped[int] = mapped_column(ForeignKey("olts.id", ondelete="CASCADE"))
    index: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(64))
    type: Mapped[str] = mapped_column(String(32))   # e.g. "GPON-card", "EPON-card"
    state: Mapped[str] = mapped_column(String(16), default="up")

    olt: Mapped[OLT] = relationship(back_populates="slots")
