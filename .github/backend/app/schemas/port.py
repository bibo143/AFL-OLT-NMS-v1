"""Port + threshold DTOs."""
from __future__ import annotations
from typing import Optional
from pydantic import BaseModel


class PortOut(BaseModel):
    id: int
    olt_id: int
    slot_index: int
    idx: int
    label: str
    mode: str
    state: str
    admin_state: str
    tx_dbm: Optional[float] = None
    rx_dbm: Optional[float] = None
    distance_km: Optional[float] = None
    util_pct: float
    onu_count: int
    last_polled_at: Optional[str] = None


class PortIn(BaseModel):
    label: Optional[str] = None
    admin_state: Optional[str] = None
    mode: Optional[str] = None


class ThresholdOut(BaseModel):
    port_id: int
    rx_warn_dbm: float
    rx_fail_dbm: float
    tx_warn_dbm: float
    onu_low_warn: int


class ThresholdIn(ThresholdOut):
    pass
