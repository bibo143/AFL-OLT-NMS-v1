"""Alarm services: acknowledge, clear, notify."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Iterable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.alarm import Alarm
from app.services.notifications import notify


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def acknowledge(session: AsyncSession, alarm_ids: Iterable[int], user: str, note: str | None = None) -> int:
    ids = list(alarm_ids)
    if not ids:
        return 0
    res = await session.execute(
        update(Alarm).where(Alarm.id.in_(ids), Alarm.state == "active")
        .values(state="acknowledged", ack_by=user, updated_at=_now())
    )
    return res.rowcount or 0


async def clear(session: AsyncSession, alarm_ids: Iterable[int], user: str) -> int:
    ids = list(alarm_ids)
    if not ids:
        return 0
    res = await session.execute(
        update(Alarm).where(Alarm.id.in_(ids), Alarm.state != "cleared")
        .values(state="cleared", clr_by=user, cleared_at=_now(), updated_at=_now())
    )
    # Notify a clearing webhook payload
    try:
        await notify({"action": "clear", "ids": ids, "by": user})
    except Exception:
        pass
    return res.rowcount or 0


async def list_active(session: AsyncSession, limit: int = 200, severity: str | None = None):
    q = select(Alarm).where(Alarm.state == "active").order_by(Alarm.created_at.desc()).limit(limit)
    if severity:
        q = q.where(Alarm.severity == severity)
    res = await session.execute(q)
    return list(res.scalars().all())
