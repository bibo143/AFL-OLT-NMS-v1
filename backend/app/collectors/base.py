"""Common collector types and the abstract Collector."""
from __future__ import annotations
import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol


@dataclass
class PortTelemetry:
    slot_index: int
    idx: int
    label: str
    mode: str                # 'GPON' | 'EPON'
    state: str               # 'up' | 'down' | 'empty'
    tx_dbm: float | None = None
    rx_dbm: float | None = None
    distance_km: float | None = None
    util_pct: float | None = None


@dataclass
class ONUTelemetry:
    port_ref: tuple[int, int]            # (slot_index, idx)
    onu_index: int                       # 1..128
    serial: str
    name: str | None
    vendor: str | None
    model: str | None
    rx_dbm: float | None
    status: str                          # 'online' | 'offline' | 'degraded'
    up_mbps: float
    down_mbps: float


@dataclass
class OLTTelemetry:
    olt_name: str
    ip: str
    sw_version: str | None
    uplink_state: str                    # 'up' | 'down'
    uplink_rx_dbm: float | None
    timestamp: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    slots: list[dict] = field(default_factory=list)
    ports: list[PortTelemetry] = field(default_factory=list)
    onus: list[ONUTelemetry] = field(default_factory=list)
    cpu_pct: float | None = None
    mem_pct: float | None = None
    uptime_s: int | None = None


class CollectorError(Exception):
    pass


class Collector(Protocol):
    name: str

    async def connect(self) -> None: ...
    async def close(self) -> None: ...
    async def test(self) -> dict: ...
    async def poll_system(self) -> dict: ...
    async def poll_ports(self) -> list[PortTelemetry]: ...
    async def poll_onus(self, ports: list[PortTelemetry]) -> list[ONUTelemetry]: ...


async def retry(coro_factory, attempts: int = 2, base_delay: float = 0.4):
    last = None
    for i in range(attempts):
        try:
            return await coro_factory()
        except Exception as e:  # noqa: BLE001
            last = e
            await asyncio.sleep(base_delay * (2 ** i))
    raise CollectorError(str(last) if last else "retry failed")
