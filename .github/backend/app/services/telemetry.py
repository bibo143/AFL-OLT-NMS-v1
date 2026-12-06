"""CollectorService: orchestrates collectors per OLT, persists telemetry,
samples metrics, and raises alarms.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.collectors.base import CollectorError, OLTTelemetry, PortTelemetry, ONUTelemetry
from app.core.config import get_settings
from app.models.olt import OLT, OLTSlot
from app.models.port import Port, PortThreshold
from app.models.onu import ONU
from app.models.alarm import Alarm
from app.models.metric import MetricSample
from app.services import alarms as alarm_svc
from app.collectors.snmp_vsol import SnmpVSOLCollector
from app.collectors.telnet_fallback import TelnetVSOLCollector

log = logging.getLogger("olt.telemetry")


def _now() -> datetime:
    return datetime.now(timezone.utc)


class CollectorService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def poll_olt(self, olt_id: int) -> dict:
        olt = await self.session.get(OLT, olt_id)
        if not olt:
            raise CollectorError(f"OLT id {olt_id} not found")
        if not olt.poll_enabled:
            return {"skipped": True}

        snmp = SnmpVSOLCollector(olt.ip, olt.snmp_community, olt.snmp_version,
                                  olt.snmp_port, olt.snmp_user,
                                  olt.snmp_auth_key, olt.snmp_priv_key)

        telnet = None
        if olt.management_user and olt.management_password_enc:
            from app.core.crypto import decrypt
            try:
                pw = decrypt(olt.management_password_enc)
                telnet = TelnetVSOLCollector(olt.ip, olt.management_user, pw,
                                              olt.telnet_port or 23)
            except Exception as e:
                log.info("telnet setup failed for %s: %s", olt.name, e)

        return await self._run_poll(olt, snmp, telnet)

    async def _run_poll(self, olt: OLT, snmp: SnmpVSOLCollector,
                         telnet: Optional[TelnetVSOLCollector]) -> dict:
        s = get_settings()
        olt.last_polled_at = _now()
        olt.last_error = None
        ports: list[PortTelemetry] = []
        onus: list[ONUTelemetry] = []
        used = []

        # Try SNMP first
        try:
            res = await asyncio.wait_for(snmp.test(), timeout=s.snmp_timeout_s + 2)
            if res.get("snmp_ok"):
                ports = await asyncio.wait_for(snmp.poll_ports(), timeout=s.snmp_timeout_s + 5)
                onus = await asyncio.wait_for(
                    snmp.poll_onus(ports), timeout=s.snmp_timeout_s * 2 + 5,
                )
                used.append(("snmp", ports, onus))
                olt.last_status = "up"
                olt.sw_version = (res.get("system") or {}).get("descr")
        except Exception as e:
            log.info("snmp poll %s failed: %s", olt.name, e)

        # If SNMP returned nothing, fall back to Telnet
        if not ports and telnet is not None:
            try:
                await telnet.connect()
                ports = await telnet.poll_ports()
                onus = await telnet.poll_onus(ports)
                used.append(("telnet", ports, onus))
                olt.last_status = "up"
            except Exception as e:
                olt.last_status = "error"
                olt.last_error = str(e)[:240]
                log.warning("telnet poll %s failed: %s", olt.name, e)
            finally:
                try:
                    await telnet.close()
                except Exception:
                    pass

        if not used:
            olt.last_status = olt.last_status or "error"
            olt.last_error = olt.last_error or "no usable collector"
            await self.session.commit()
            return {"olt": olt.id, "ok": False, "error": olt.last_error}

        # Persist ports + ONUs
        await self._persist(olt, ports, onus)
        await self._evaluate_alarms(olt, ports, onus)
        await self._sample_metrics(olt, ports, onus)
        await self.session.commit()
        return {"olt": olt.id, "ok": True, "ports": len(ports), "onus": len(onus), "via": used[0][0]}

    async def _persist(self, olt: OLT, ports: list[PortTelemetry],
                        onus: list[ONUTelemetry]) -> None:
        # Ensure at least one slot row exists; create default slots if needed.
        slots_res = await self.session.execute(select(OLTSlot).where(OLTSlot.olt_id == olt.id))
        existing_slots = list(slots_res.scalars().all())
        if not existing_slots:
            seen_slots = {p.slot_index for p in ports}
            for s in sorted(seen_slots) or [1]:
                self.session.add(OLTSlot(olt_id=olt.id, index=s, label=f"SLOT-{s}",
                                          type="GPON-card", state="up"))
            await self.session.flush()

        # Upsert ports by (olt_id, slot_index, idx)
        for pt in ports:
            res = await self.session.execute(
                select(Port).where(
                    Port.olt_id == olt.id,
                    Port.slot_index == pt.slot_index,
                    Port.idx == pt.idx,
                )
            )
            row = res.scalar_one_or_none()
            if not row:
                row = Port(
                    olt_id=olt.id, slot_index=pt.slot_index, idx=pt.idx,
                    label=f"0/{pt.slot_index}/{pt.idx}", mode=pt.mode,
                    state=pt.state, admin_state="up",
                )
                self.session.add(row)
                await self.session.flush()
                # Default threshold
                self.session.add(PortThreshold(
                    port_id=row.id,
                    rx_warn_dbm=s.rx_warn_dbm,
                    rx_fail_dbm=s.rx_fail_dbm,
                    tx_warn_dbm=s.tx_warn_dbm,
                ))
            row.state = pt.state
            row.tx_dbm = pt.tx_dbm if pt.tx_dbm is not None else row.tx_dbm
            row.rx_dbm = pt.rx_dbm if pt.rx_dbm is not None else row.rx_dbm
            row.distance_km = pt.distance_km if pt.distance_km is not None else row.distance_km
            row.util_pct = (pt.util_pct or row.util_pct or 0.0)
            row.last_polled_at = _now()

        # Upsert ONUs
        for onu in onus:
            res = await self.session.execute(
                select(Port).where(
                    Port.olt_id == olt.id,
                    Port.slot_index == onu.port_ref[0],
                    Port.idx == onu.port_ref[1],
                )
            )
            port_row = res.scalar_one_or_none()
            if not port_row:
                continue
            res = await self.session.execute(
                select(ONU).where(ONU.port_id == port_row.id, ONU.serial == onu.serial)
            )
            row = res.scalar_one_or_none()
            if not row:
                row = ONU(
                    port_id=port_row.id, onu_index=onu.onu_index,
                    serial=onu.serial, name=onu.name,
                    vendor=onu.vendor, model=onu.model,
                )
                self.session.add(row)
            row.rx_dbm = onu.rx_dbm
            row.status = onu.status
            row.up_mbps = onu.up_mbps
            row.down_mbps = onu.down_mbps
            row.last_polled_at = _now()
            if row.status == "online" and not row.online_at:
                row.online_at = _now()
            if row.status == "online":
                row.online_at = row.online_at or _now()
            port_row.onu_count = sum(
                1 for o in onus if o.port_ref == onu.port_ref
            )
        await self.session.flush()

    async def _evaluate_alarms(self, olt: OLT, ports: list[PortTelemetry],
                                  onus: list[ONUTelemetry]) -> None:
        # Bulk load existing active alarms for this OLT for diffing.
        res = await self.session.execute(
            select(Alarm).where(Alarm.olt_id == olt.id, Alarm.state == "active")
        )
        active = {a.type + "|" + (a.object_ref or ""): a for a in res.scalars().all()}

        # Port-level alarms
        for pt in ports:
            self._raise_port_alarm(olt, pt, active)
        # ONU degraded count per port
        per_port_bad: dict[tuple[int, int], int] = {}
        for onu in onus:
            if onu.status in ("degraded", "offline"):
                per_port_bad[onu.port_ref] = per_port_bad.get(onu.port_ref, 0) + 1

        # OLT-level uplink alarm
        if olt.last_status == "error":
            self._maybe_raise(active, olt, "olt", f"olt:{olt.id}", "critical",
                                "LINK_DN", f"OLT unreachable: {olt.last_error}")

        await self.session.flush()

    def _raise_port_alarm(self, olt, pt: PortTelemetry, active: dict[str, Alarm]) -> None:
        if pt.state == "down":
            self._maybe_raise(active, olt, "port",
                                f"port:{olt.id}/{pt.slot_index}/{pt.idx}",
                                "critical", "LOS", f"PON 0/{pt.slot_index}/{pt.idx} loss of signal")
            return
        if pt.state == "empty":
            return
        if pt.rx_dbm is not None and pt.rx_dbm <= -30:
            self._maybe_raise(active, olt, "port",
                                f"port:{olt.id}/{pt.slot_index}/{pt.idx}",
                                "major", "RX_LOW",
                                f"PON 0/{pt.slot_index}/{pt.idx} RX {pt.rx_dbm:.1f} dBm (fail)")
        elif pt.rx_dbm is not None and pt.rx_dbm <= -27:
            self._maybe_raise(active, olt, "port",
                                f"port:{olt.id}/{pt.slot_index}/{pt.idx}",
                                "minor", "RX_LOW",
                                f"PON 0/{pt.slot_index}/{pt.idx} RX {pt.rx_dbm:.1f} dBm (warn)")
        if pt.tx_dbm is not None and pt.tx_dbm > 3.5:
            self._maybe_raise(active, olt, "port",
                                f"port:{olt.id}/{pt.slot_index}/{pt.idx}",
                                "warning", "TX_HIGH",
                                f"PON 0/{pt.slot_index}/{pt.idx} TX {pt.tx_dbm:.1f} dBm elevated")

    def _maybe_raise(self, active: dict[str, Alarm], olt, kind: str, ref: str,
                      severity: str, atype: str, message: str) -> None:
        key = atype + "|" + ref
        if key in active:
            # Already active: increment occurrences, refresh message
            a = active[key]
            a.occurrences += 1
            a.message = message
            a.updated_at = _now()
            return
        self.session.add(Alarm(
            severity=severity, state="active", type=atype, message=message,
            olt_id=olt.id, olt_name=olt.name,
            object_kind=kind, object_ref=ref,
            object_label=ref,
        ))

    async def _sample_metrics(self, olt: OLT, ports: list[PortTelemetry],
                                onus: list[ONUTelemetry]) -> None:
        # OLT-level sample
        self.session.add(MetricSample(target_kind="olt", target_id=olt.id,
                                        metric="uplink_state", value=1.0 if olt.last_status == "up" else 0.0))
        for pt in ports:
            # Recover Port id from DB
            res = await self.session.execute(
                select(Port).where(Port.olt_id == olt.id,
                                    Port.slot_index == pt.slot_index, Port.idx == pt.idx)
            )
            prow = res.scalar_one_or_none()
            if not prow:
                continue
            for metric, val in (("rx_dbm", pt.rx_dbm), ("tx_dbm", pt.tx_dbm),
                                  ("util_pct", pt.util_pct)):
                if val is None:
                    continue
                self.session.add(MetricSample(target_kind="port",
                                                target_id=prow.id, metric=metric, value=val))
        for onu in onus:
            res = await self.session.execute(
                select(Port).where(Port.olt_id == olt.id,
                                    Port.slot_index == onu.port_ref[0], Port.idx == onu.port_ref[1])
            )
            prow = res.scalar_one_or_none()
            if not prow:
                continue
            res = await self.session.execute(
                select(ONU).where(ONU.port_id == prow.id, ONU.serial == onu.serial)
            )
            orow = res.scalar_one_or_none()
            if not orow:
                continue
            for metric, val in (("rx_dbm", onu.rx_dbm), ("up_mbps", onu.up_mbps),
                                  ("down_mbps", onu.down_mbps)):
                if val is None:
                    continue
                self.session.add(MetricSample(target_kind="onu",
                                                target_id=orow.id, metric=metric, value=val))
