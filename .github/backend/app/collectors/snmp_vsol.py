"""SNMP collector for VSOL Mini 1600D OLTs.

The device exposes a subset of standard MIB-II plus a vendor tree. SNMPv2c
is supported broadly; SNMPv3 only on later firmwares. We default to v2c.

This module is intentionally tolerant: missing OIDs / empty varbinds fail
softly so a fallback collector can take over.
"""
from __future__ import annotations
import asyncio
import math
from typing import Optional

from pysnmp.hlapi.asyncio import (
    SnmpEngine, CommunityData, UsmUserData,
    UdpTransportTarget, ContextData,
    ObjectType, ObjectIdentity,
    get_cmd, walk_cmd,
    usmHMACSHAAuthProtocol, usmAesCfb128Protocol,
    usmNoAuthProtocol, usmNoPrivProtocol,
)

from app.collectors.base import (
    CollectorError, PortTelemetry, ONUTelemetry, OLTTelemetry, retry,
)
from app.core.config import get_settings


# ---- OID constants ---------------------------------------------------------
# Enterprise / VSOL private tree varies by firmware; we try a known set.
# Rename "VSOL_ENTERPRISE_BASE" in env if you discover the right one for your firmware.

VSOL_ENTERPRISE_BASE = "1.3.6.1.4.1.37954"      # common in many VSOL firmwares
ALT_ENTERPRISE_BASE   = "1.3.6.1.4.1.34963"      # BATM-VSOL variant used by some

# Standard MIB-II & IF-MIB
OID_sysDescr   = "1.3.6.1.2.1.1.1.0"
OID_sysUpTime  = "1.3.6.1.2.1.1.3.0"           # timeticks / 100 = seconds
OID_ifNumber   = "1.3.6.1.2.1.2.1.0"
OID_ifDescr    = "1.3.6.1.2.1.2.2.1.2"         # walk
OID_ifOper     = "1.3.6.1.2.1.2.2.1.8"         # 1=up,2=down,...

# VSOL GPON port table (best-effort; community-discovered OIDs)
VSOL_GPON_PORT_TX   = f"{VSOL_ENTERPRISE_BASE}.1.1.2.1.5"   # 0.01 dBm
VSOL_GPON_PORT_RX   = f"{VSOL_ENTERPRISE_BASE}.1.1.2.1.6"
VSOL_GPON_PORT_DIST = f"{VSOL_ENTERPRISE_BASE}.1.1.2.1.7"   # meters
VSOL_GPON_ONU_RX    = f"{VSOL_ENTERPRISE_BASE}.1.1.3.1.4"   # per ONU
VSOL_GPON_ONU_STATUS= f"{VSOL_ENTERPRISE_BASE}.1.1.3.1.5"   # 1=up,2=down
VSOL_GPON_ONU_SERIAL= f"{VSOL_ENTERPRISE_BASE}.1.1.3.1.3"
VSOL_GPON_ONU_DIST  = f"{VSOL_ENTERPRISE_BASE}.1.1.3.1.6"

ALT_GPON_PORT_TX   = f"{ALT_ENTERPRISE_BASE}.2.12.1.1.5"
ALT_GPON_PORT_RX   = f"{ALT_ENTERPRISE_BASE}.2.12.1.1.6"
ALT_GPON_PORT_DIST = f"{ALT_ENTERPRISE_BASE}.2.12.1.1.7"


def _auth(community: str, version: str, user: str | None, authk: str | None, privk: str | None):
    if version == "3":
        ap = usmHMACSHAAuthProtocol if authk else usmNoAuthProtocol
        pp = usmAesCfb128Protocol if privk else usmNoPrivProtocol
        return UsmUserData(user or "manager", authKey=authk or None, privKey=privk or None,
                            authProtocol=ap, privProtocol=pp)
    return CommunityData(community, mpModel=1)   # 1 == v2c


def _parse_ticks_to_seconds(v: int) -> int:
    return int(v // 100)


class SnmpVSOLError(CollectorError):
    pass


class SnmpVSOLClient:
    """Single-shot helper: builds an engine per call. For a polling run we
    reuse one engine to amortize session setup."""

    def __init__(self, ip: str, community: str, version: str = "2c",
                 port: int = 161, user: str | None = None,
                 auth_key: str | None = None, priv_key: str | None = None,
                 timeout_s: float | None = None, retries: int | None = None,
                 engine: SnmpEngine | None = None):
        self.ip = ip
        self.community = community
        self.version = version
        self.port = port
        self.user = user
        self.auth_key = auth_key
        self.priv_key = priv_key
        s = get_settings()
        self.timeout_s = timeout_s if timeout_s is not None else s.snmp_timeout_s
        self.retries = retries if retries is not None else s.snmp_retries
        self.engine = engine or SnmpEngine()
        self._auth_data = _auth(community, version, user, auth_key, priv_key)

    async def get(self, oid: str) -> object | None:
        target = UdpTransportTarget((self.ip, self.port), timeout=self.timeout_s, retries=self.retries)
        err, status, _idx, vbs = await get_cmd(
            self.engine, self._auth_data, target, ContextData(),
            ObjectType(ObjectIdentity(oid)),
        )
        if err or status and status.errorStatus:
            return None
        for vb in vbs:
            return vb[1].prettyPrint()
        return None

    async def walk(self, oid: str) -> list[tuple[str, str]]:
        target = UdpTransportTarget((self.ip, self.port), timeout=self.timeout_s, retries=self.retries)
        out: list[tuple[str, str]] = []
        # One walkCmd call already supports the whole tree; iterate (a,b,c,d,e)
        async for err, status, _idx, vbs in walk_cmd(
            self.engine, self._auth_data, target, ContextData(),
            ObjectType(ObjectIdentity(oid)),
            lexicographicMode=False,
        ):
            if err or (status and status.errorStatus and status.errorStatus != 2):  # 2 = noSuchObject end
                break
            stop = False
            for vb in vbs:
                if not vb[1].isSameTypeWith(vb[1]):
                    continue
                out.append((str(vb[0]), vb[1].prettyPrint()))
            if stop:
                break
        return out


class SnmpVSOLCollector:
    """High-level collector over SnmpVSOLClient."""
    name = "snmp:vsol"

    def __init__(self, ip: str, community: str = "public", version: str = "2c",
                 port: int = 161, user: str | None = None,
                 auth_key: str | None = None, priv_key: str | None = None):
        self.client = SnmpVSOLClient(ip, community, version, port, user, auth_key, priv_key)
        self._connected = False

    async def connect(self) -> None:
        self._connected = True

    async def close(self) -> None:
        # SnmpEngine is closed by GC; nothing explicit needed for our usage.
        self._connected = False

    async def test(self) -> dict:
        try:
            descr = await retry(lambda: self.client.get(OID_sysDescr))
            uptime = await retry(lambda: self.client.get(OID_sysUpTime))
            try:
                up_s = _parse_ticks_to_seconds(int(str(uptime).split(" ")[0])) if uptime else None
            except Exception:
                up_s = None
            return {
                "snmp_ok": descr is not None or uptime is not None,
                "system": {"descr": descr, "uptime_s": up_s},
            }
        except SnmpVSOLError as e:
            return {"snmp_ok": False, "error": str(e)}

    async def poll_system(self) -> dict:
        return await self.test()

    async def poll_ports(self) -> list[PortTelemetry]:
        # Try VSOL first, then alt enterprise base; merge.
        ports: dict[tuple[int, int], PortTelemetry] = {}

        rx_pairs = await retry(lambda: self.client.walk(VSOL_GPON_PORT_RX))
        tx_pairs = await retry(lambda: self.client.walk(VSOL_GPON_PORT_TX))
        dist_pairs = await retry(lambda: self.client.walk(VSOL_GPON_PORT_DIST))

        for oid, val in rx_pairs:
            # OID tail example: ".x.y.z" where the last two components are
            # slot and port index (varies by firmware). We parse the last 2 ints.
            tail = [int(p) for p in oid.split(".")[-2:] if p.isdigit()]
            if len(tail) != 2:
                continue
            slot, idx = tail
            try:
                rx = float(val) / 100.0
            except Exception:
                rx = None
            pt = ports.setdefault((slot, idx), PortTelemetry(slot, idx, f"0/{slot}/{idx}", "GPON", "up"))
            pt.rx_dbm = rx

        for oid, val in tx_pairs:
            tail = [int(p) for p in oid.split(".")[-2:] if p.isdigit()]
            if len(tail) != 2:
                continue
            slot, idx = tail
            try:
                tx = float(val) / 100.0
            except Exception:
                tx = None
            pt = ports.setdefault((slot, idx), PortTelemetry(slot, idx, f"0/{slot}/{idx}", "GPON", "up"))
            pt.tx_dbm = tx

        for oid, val in dist_pairs:
            tail = [int(p) for p in oid.split(".")[-2:] if p.isdigit()]
            if len(tail) != 2:
                continue
            slot, idx = tail
            try:
                meters = float(val)
            except Exception:
                meters = None
            pt = ports.setdefault((slot, idx), PortTelemetry(slot, idx, f"0/{slot}/{idx}", "GPON", "up"))
            pt.distance_km = round(meters / 1000.0, 3) if meters is not None else None

        # If primary tree returned nothing useful, try alt enterprise base
        if not ports:
            for oid, val in await retry(lambda: self.client.walk(ALT_GPON_PORT_RX)):
                tail = [int(p) for p in oid.split(".")[-2:] if p.isdigit()]
                if len(tail) != 2:
                    continue
                slot, idx = tail
                try: rx = float(val) / 100.0
                except Exception: rx = None
                pt = ports.setdefault((slot, idx), PortTelemetry(slot, idx, f"0/{slot}/{idx}", "GPON", "up"))
                pt.rx_dbm = rx

        # Also pull ifOperStatus from standard MIB to determine port admin/oper state
        if_pairs = await retry(lambda: self.client.walk(OID_ifOper))
        for oid, val in if_pairs:
            # ifOperStatus.<ifIndex> - we don't have a stable ifIndex -> slot/port mapping
            # without deserialization, so we keep it as a hint only.
            pass

        # Mark empty if all-null rx & tx: leave state='unknown' so caller decides
        for pt in ports.values():
            if pt.rx_dbm is None and pt.tx_dbm is None:
                pt.state = "empty"
        return list(ports.values())

    async def poll_onus(self, ports: list[PortTelemetry]) -> list[ONUTelemetry]:
        out: list[ONUTelemetry] = []
        # Last 3 OID elements are typically slot.port.onu_index
        serial_pairs = await retry(lambda: self.client.walk(VSOL_GPON_ONU_SERIAL))
        status_pairs = await retry(lambda: self.client.walk(VSOL_GPON_ONU_STATUS))
        rx_pairs     = await retry(lambda: self.client.walk(VSOL_GPON_ONU_RX))

        # Build indexed lookups
        status_by_idx: dict[tuple[int, int, int], int] = {}
        for oid, val in status_pairs:
            tail = [int(p) for p in oid.split(".")[-3:] if p.isdigit()]
            if len(tail) != 3: continue
            slot, port_idx, onu_idx = tail
            try: status_by_idx[(slot, port_idx, onu_idx)] = int(val)
            except Exception: pass

        rx_by_idx: dict[tuple[int, int, int], float] = {}
        for oid, val in rx_pairs:
            tail = [int(p) for p in oid.split(".")[-3:] if p.isdigit()]
            if len(tail) != 3: continue
            slot, port_idx, onu_idx = tail
            try: rx_by_idx[(slot, port_idx, onu_idx)] = float(val) / 100.0
            except Exception: pass

        for oid, val in serial_pairs:
            tail = [int(p) for p in oid.split(".")[-3:] if p.isdigit()]
            if len(tail) != 3:
                continue
            slot, port_idx, onu_idx = tail
            st_int = status_by_idx.get((slot, port_idx, onu_idx), 1)
            st = "online" if st_int == 1 else "offline"
            rx = rx_by_idx.get((slot, port_idx, onu_idx))
            if rx is not None and rx < -30: st = "offline"
            elif rx is not None and rx < -27: st = "degraded"
            out.append(ONUTelemetry(
                port_ref=(slot, port_idx),
                onu_index=onu_idx,
                serial=str(val).strip().upper(),
                name=None,
                vendor=None,
                model=None,
                rx_dbm=rx,
                status=st,
                up_mbps=0.0,
                down_mbps=0.0,
            ))
        return out
