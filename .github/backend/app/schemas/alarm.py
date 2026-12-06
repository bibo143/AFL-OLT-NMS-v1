"""Alarm DTOs."""
from __future__ import annotations
import datetime as dt
from typing import List, Optional

from pydantic import BaseModel


class AlarmOut(BaseModel):
    id: int
    created_at: dt.datetime
    updated_at: dt.datetime
    cleared_at: Optional[dt.datetime] = None
    severity: str
    state: str
    type: str
    message: str
    olt_id: Optional[int] = None
    olt_name: Optional[str] = None
    object_kind: Optional[str] = None
    object_ref: Optional[str] = None
    object_label: Optional[str] = None
    ack_by: Optional[str] = None
    clr_by: Optional[str] = None
    occurrences: int


class AlarmAckIn(BaseModel):
    note: Optional[str] = None


class AlarmFilter(BaseModel):
    state: Optional[str] = None
    severity: Optional[str] = None
    olt_id: Optional[int] = None
    type: Optional[str] = None
    since: Optional[dt.datetime] = None
    limit: int = 200
