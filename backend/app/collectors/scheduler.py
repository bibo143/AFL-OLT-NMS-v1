"""Polling scheduler using APScheduler.

Runs an asyncio-compatible job every N seconds, walks all OLTs flagged
poll_enabled, and pushes telemetry through CollectorService.
"""
from __future__ import annotations
import asyncio
import logging
from datetime import datetime, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger

from app.collectors.base import CollectorError
from app.collectors.snmp_vsol import SnmpVSOLCollector
from app.collectors.telnet_fallback import TelnetVSOLCollector
from app.core.config import get_settings
from app.services.telemetry import CollectorService
from app.db import SessionLocal

log = logging.getLogger("olt.scheduler")
_started = False
_scheduler: AsyncIOScheduler | None = None


def _make_collector(olt_record):
    s = get_settings()
    snmp = SnmpVSOLCollector(
        ip=olt_record.ip, community=olt_record.snmp_community,
        version=olt_record.snmp_version, port=olt_record.snmp_port,
        user=olt_record.snmp_user, auth_key=olt_record.snmp_auth_key,
        priv_key=olt_record.snmp_priv_key,
        timeout_s=s.snmp_timeout_s, retries=s.snmp_retries,
    )
    if olt_record.management_user and olt_record.management_password_enc:
        try:
            from app.core.crypto import decrypt
            pw = decrypt(olt_record.management_password_enc)
        except Exception:
            pw = None
        telnet = TelnetVSOLCollector(
            ip=olt_record.ip,
            user=olt_record.management_user,
            password=pw or "", port=olt_record.telnet_port or 23,
            timeout_s=s.telnet_timeout_s,
        )
    else:
        telnet = None
    return snmp, telnet


async def poll_one_olt(olt_id: int):
    """Poll a single OLT by id (used both by scheduler and ad-hoc test)."""
    async with SessionLocal() as session:
        svc = CollectorService(session)
        try:
            await svc.poll_olt(olt_id)
        except CollectorError as e:
            log.warning("poll OLT %s failed: %s", olt_id, e)


async def poll_all():
    async with SessionLocal() as session:
        olts = await svc_fetch_enabled(session)
        for o in olts:
            try:
                await poll_one_olt(o.id)
            except Exception as e:
                log.warning("loop poll OLT %s failed: %s", o.id, e)


async def svc_fetch_enabled(session):
    from sqlalchemy import select
    from app.models.olt import OLT
    r = await session.execute(select(OLT).where(OLT.poll_enabled.is_(True)))
    return list(r.scalars().all())


def start_scheduler():
    global _started, _scheduler
    if _started:
        return
    s = get_settings()
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(poll_all, IntervalTrigger(seconds=s.poll_devices_s),
                        id="poll_all_devices", max_instances=1, coalesce=True)
    _scheduler.start()
    _started = True
    log.info("scheduler started: poll_devices=%ss", s.poll_devices_s)


async def stop_scheduler():
    global _scheduler
    if _scheduler:
        _scheduler.shutdown(wait=False)
        _scheduler = None
