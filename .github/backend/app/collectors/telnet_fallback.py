"""Telnet/CLI collector for VSOL Mini 1600D OLTs.

The web UI of VSOL renders HTML scraped from a CLI; commands like
  show system
  show card
  show port state
  show port optical
  show onu info
  show onu optical
are supported and parse cleanly.

We use stdlib telnetlib (Python 3.11 still ships it) with a tight
single-connection session per poll cycle.
"""
from __future__ import annotations
import asyncio
import re
import telnetlib
from typing import Optional

from app.collectors.base import (
    CollectorError, PortTelemetry, ONUTelemetry, OLTTelemetry, retry,
)
from app.core.config import get_settings


# ---------- low-level telnet wrapper ----------
class _TelnetSession:
    """Blocking telnet session run inside a thread pool."""

    def __init__(self, host: str, port: int, user: str, password: str,
                 timeout_s: float = 5.0):
        self.host, self.port = host, port
        self.user, self.password = user, password
        self.timeout_s = timeout_s
        self.tn: telnetlib.Telnet | None = None
        self._prompt = b"#"

    def open(self) -> None:
        s = get_settings()
        timeout = self.timeout_s or s.telnet_timeout_s
        tn = telnetlib.Telnet(self.host, self.port, timeout=timeout)
        # Auth dance: expect "Username:" then "Password:"
        tn.read_until(b"Username:", timeout=timeout)
        tn.write(self.user.encode() + b"\n")
        tn.read_until(b"Password:", timeout=timeout)
        tn.write(self.password.encode() + b"\n")
        # Wait for prompt
        tn.read_until(self._prompt, timeout=timeout)
        tn.write(b"terminal length 0\n")
        tn.read_until(self._prompt, timeout=timeout)
        self.tn = tn

    def close(self) -> None:
        if self.tn:
            try: self.tn.write(b"exit\n")
            except Exception: pass
            try: self.tn.close()
            except Exception: pass
            self.tn = None

    def cmd(self, command: str) -> str:
        if not self.tn: raise CollectorError("not connected")
        self.tn.write(command.encode() + b"\n")
        out = self.tn.read_until(self._prompt, timeout=self.timeout_s)
        return out.decode(errors="ignore")


async def _run_blocking(fn, *args, **kwargs):
    return await asyncio.to_thread(fn, *args, **kwargs)


# ---------- parser helpers ----------
RE_PORT_STATE = re.compile(
    r"^PON\s+(?P<s>\d+)/(?P<p>\d+)\s+"
    r"(?P<state>UP|DOWN|EMPTY|DISABLED|UNKNOWN)\b",
    re.IGNORECASE | re.MULTILINE,
)

RE_PORT_OPTICAL = re.compile(
    r"^PON\s+(?P<s>\d+)/(?P<p>\d+)\s+"
    r"(?P<tx>-?\d+\.\d+|-?\d+)\s*dbm\s+"
    r"(?P<rx>-?\d+\.\d+|-?\d+)\s*dbm\b",
    re.IGNORECASE | re.MULTILINE,
)

RE_ONU_INFO = re.compile(
    r"^PON\s+(?P<s>\d+)/(?P<p>\d+):(?P<onu>\d+)\s+"
    r"\S*\s+(?P<serial>[A-F0-9]{8,16})\s+"
    r"(?P<name>\S+)?",
    re.IGNORECASE | re.MULTILINE,
)

RE_ONU_OPTICAL = re.compile(
    r"^PON\s+(?P<s>\d+)/(?P<p>\d+):(?P<onu>\d+)\s+"
    r"\S+\s+(?P<rx>-?\d+\.\d+|-?\d+)\s*dbm",
    re.IGNORECASE | re.MULTILINE,
)

RE_CARD = re.compile(
    r"^(?P<slot>\d+)\s+(?P<label>H\S+)\s+(?P<state>\S+)",
    re.IGNORECASE | re.MULTILINE,
)

RE_SYSTEM = re.compile(
    r"(?:Model|System)\s*[:=]\s*(?P<model>\S+)",
    re.IGNORECASE,
)


# ---------- public collector ----------
class TelnetVSOLCollector:
    name = "telnet:vsol"
    SUPPORTS_TELNET = True

    def __init__(self, ip: str, user: str, password: str, port: int = 23,
                 timeout_s: float | None = None):
        self.ip = ip
        self.user = user
        self.password = password
        self.port = port
        self.timeout_s = timeout_s
        self._session: _TelnetSession | None = None

    async def connect(self) -> None:
        self._session = _TelnetSession(self.ip, self.port, self.user, self.password, timeout_s=self.timeout_s or 0)
        await _run_blocking(self._session.open)

    async def close(self) -> None:
        if self._session:
            await _run_blocking(self._session.close)
            self._session = None

    async def test(self) -> dict:
        try:
            await self.connect()
            out = await _run_blocking(lambda: self._session.cmd("show system"))
            return {"snmp_ok": False, "system": {"descr": out.strip()[:600]}}
        except Exception as e:
            return {"snmp_ok": False, "error": str(e)}
        finally:
            await self.close()

    async def poll_system(self) -> dict:
        if not self._session:
            await self.connect()
        out = await _run_blocking(lambda: self._session.cmd("show system"))
        return {"system": {"descr": out.strip()[:600]}}

    async def poll_ports(self) -> list[PortTelemetry]:
        if not self._session:
            await self.connect()
        out_state   = await _run_blocking(lambda: self._session.cmd("show port state"))
        out_optical = await _run_blocking(lambda: self._session.cmd("show port optical"))

        state_map: dict[tuple[int, int], str] = {}
        for m in RE_PORT_STATE.finditer(out_state):
            s, p, st = int(m["s"]), int(m["p"]), m["state"].lower()
            state_map[(s, p)] = {"up": "up", "down": "down",
                                  "empty": "empty", "disabled": "down",
                                  "unknown": "unknown"}.get(st, "unknown")

        ports: dict[tuple[int, int], PortTelemetry] = {}
        for m in RE_PORT_OPTICAL.finditer(out_optical):
            s, p = int(m["s"]), int(m["p"])
            try: tx = float(m["tx"])
            except Exception: tx = None
            try: rx = float(m["rx"])
            except Exception: rx = None
            pt = ports.setdefault((s, p), PortTelemetry(s, p, f"0/{s}/{p}", "GPON", "up"))
            pt.tx_dbm = tx
            pt.rx_dbm = rx
            pt.state = state_map.get((s, p), "up")
        # Inherit state for ports that only showed up in state line
        for (s, p), st in state_map.items():
            pt = ports.setdefault((s, p), PortTelemetry(s, p, f"0/{s}/{p}", "GPON", st))
            pt.state = st
        return list(ports.values())

    async def poll_onus(self, ports: list[PortTelemetry]) -> list[ONUTelemetry]:
        if not self._session:
            await self.connect()
        out_info   = await _run_blocking(lambda: self._session.cmd("show onu info"))
        out_optical= await _run_blocking(lambda: self._session.cmd("show onu optical"))
        rx_lookup: dict[tuple[int, int, int], float] = {}
        for m in RE_ONU_OPTICAL.finditer(out_optical):
            try:
                rx_lookup[(int(m["s"]), int(m["p"]), int(m["onu"]))] = float(m["rx"])
            except Exception:
                continue
        out: list[ONUTelemetry] = []
        for m in RE_ONU_INFO.finditer(out_info):
            s, p, onu_idx = int(m["s"]), int(m["p"]), int(m["onu"])
            serial = m["serial"].strip().upper()
            rx = rx_lookup.get((s, p, onu_idx))
            if rx is None:
                status = "online"
            elif rx < -30:
                status = "offline"
            elif rx < -27:
                status = "degraded"
            else:
                status = "online"
            out.append(ONUTelemetry(
                port_ref=(s, p),
                onu_index=onu_idx,
                serial=serial,
                name=(m["name"] or "").strip() or None,
                vendor=None, model=None,
                rx_dbm=rx, status=status,
                up_mbps=0.0, down_mbps=0.0,
            ))
        return out
