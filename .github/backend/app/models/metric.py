"""Time-series metrics + audit logs.

We avoid a full TSDB for the MVP and store compact rows in Postgres;
partition by day can be added later via pg_partman or timescaledb.
"""
from __future__ import annotations
import datetime as dt

from sqlalchemy import String, Float, DateTime, Integer, Index, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class MetricSample(Base):
    __tablename__ = "metric_samples"
    __table_args__ = (
        Index("ix_metric_target_time", "target_kind", "target_id", "metric", "ts"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    target_kind: Mapped[str] = mapped_column(String(16))   # olt / port / onu
    target_id: Mapped[int] = mapped_column(Integer)
    metric: Mapped[str] = mapped_column(String(32))        # rx_dbm, tx_dbm, up_mbps, etc.
    value: Mapped[float] = mapped_column(Float)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=dt.datetime.utcnow)
    actor: Mapped[str] = mapped_column(String(64))
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str | None] = mapped_column(String(255), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
