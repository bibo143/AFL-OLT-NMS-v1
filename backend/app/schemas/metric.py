"""Metric time-series DTOs."""
from __future__ import annotations
import datetime as dt
from typing import List
from pydantic import BaseModel


class MetricQuery(BaseModel):
    target_kind: str                  # olt | port | onu
    target_id: int
    metric: str                       # rx_dbm, tx_dbm, up_mbps, down_mbps, util_pct
    since: dt.datetime
    until: dt.datetime | None = None
    step_s: int = 60                  # request size
    limit: int = 2000


class MetricPoint(BaseModel):
    ts: dt.datetime
    value: float


class MetricSeries(BaseModel):
    target_kind: str
    target_id: int
    metric: str
    points: List[MetricPoint]
