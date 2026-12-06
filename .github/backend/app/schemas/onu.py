"""ONU DTOs."""
from __future__ import annotations
import datetime as dt
from typing import Optional

from pydantic import BaseModel


class ONUOut(BaseModel):
    id: int
    port_id: int
    onu_index: int
    serial: str
    name: Optional[str] = None
    description: Optional[str] = None
    vendor: Optional[str] = None
    model: Optional[str] = None
    rx_dbm: Optional[float] = None
    status: str
    up_mbps: float
    down_mbps: float
    online_at: Optional[dt.datetime] = None
    last_polled_at: Optional[dt.datetime] = None
