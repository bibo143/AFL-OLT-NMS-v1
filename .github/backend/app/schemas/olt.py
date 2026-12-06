"""OLT inventory DTOs."""
from __future__ import annotations
import datetime as dt
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator, IPvAnyAddress


class OLTIn(BaseModel):
    name: str = Field(min_length=2, max_length=64)
    site: Optional[str] = None
    vendor: str = "VSOL"
    model: str = "Mini 1600D"
    ip: str
    snmp_community: str = "public"
    snmp_version: str = Field("2c", pattern="^(2c|3)$")
    snmp_port: int = 161
    snmp_user: Optional[str] = None
    snmp_auth_key: Optional[str] = None
    snmp_priv_key: Optional[str] = None
    telnet_port: Optional[int] = 23
    ssh_port: Optional[int] = 22
    management_user: Optional[str] = None
    management_password: Optional[str] = None
    uplink_gbps: float = 10.0
    poll_enabled: bool = True

    @field_validator("ip")
    @classmethod
    def _v_ip(cls, v: str) -> str:
        IPvAnyAddress(v)
        return v


class OLTOut(BaseModel):
    id: int
    name: str
    site: Optional[str] = None
    vendor: str
    model: str
    sw_version: Optional[str] = None
    ip: str
    uplinks: List[dict] = []
    uplink_gbps: float
    poll_enabled: bool
    last_polled_at: Optional[dt.datetime] = None
    last_status: Optional[str] = None
    last_error: Optional[str] = None
    slot_count: int = 0
    port_count: int = 0
    onu_count: int = 0


class OLTTestOut(BaseModel):
    ok: bool
    latency_ms: Optional[float] = None
    snmp_ok: bool = False
    system: dict = {}
    error: Optional[str] = None
