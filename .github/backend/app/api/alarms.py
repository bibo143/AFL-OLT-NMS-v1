"""/api/alarms — list/ack/clear + CSV export."""
from __future__ import annotations
import csv
import io
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import ROLE_OPERATOR
from app.core.deps import get_current_user, require_role
from app.db import get_session
from app.models.alarm import Alarm
from app.models.user import User
from app.schemas.alarm import AlarmOut
from app.services import alarms as alarm_svc
from app.services.events import publish_alarm_change


router = APIRouter(prefix="/api/alarms", tags=["alarms"])


def _to_out(a: Alarm) -> AlarmOut:
    return AlarmOut(
        id=a.id, created_at=a.created_at, updated_at=a.updated_at,
        cleared_at=a.cleared_at,
        severity=a.severity, state=a.state, type=a.type, message=a.message,
        olt_id=a.olt_id, olt_name=a.olt_name,
        object_kind=a.object_kind, object_ref=a.object_ref,
        object_label=a.object_label,
        ack_by=a.ack_by, clr_by=a.clr_by, occurrences=a.occurrences,
    )


@router.get("", response_model=List[AlarmOut])
async def list_alarms(state: Optional[str] = None,
                       severity: Optional[str] = None,
                       olt_id: Optional[int] = None,
                       limit: int = 500,
                       session: AsyncSession = Depends(get_session),
                       _: User = Depends(get_current_user)):
    q = select(Alarm).order_by(Alarm.updated_at.desc()).limit(limit)
    if state: q = q.where(Alarm.state == state)
    if severity: q = q.where(Alarm.severity == severity)
    if olt_id: q = q.where(Alarm.olt_id == olt_id)
    res = await session.execute(q)
    return [_to_out(a) for a in res.scalars().all()]


@router.post("/ack")
async def ack(ids: List[int], session: AsyncSession = Depends(get_session),
               user: User = Depends(require_role(ROLE_OPERATOR))):
    n = await alarm_svc.acknowledge(session, ids, user.username)
    for i in ids:
        await publish_alarm_change("ack", i, by=user.username)
    await session.commit()
    return {"ok": True, "count": n}


@router.post("/clear")
async def clear_(ids: List[int], session: AsyncSession = Depends(get_session),
                  user: User = Depends(require_role(ROLE_OPERATOR))):
    n = await alarm_svc.clear(session, ids, user.username)
    for i in ids:
        await publish_alarm_change("clear", i, by=user.username)
    await session.commit()
    return {"ok": True, "count": n}


@router.get("/export.csv")
async def export_csv(state: Optional[str] = None,
                      severity: Optional[str] = None,
                      session: AsyncSession = Depends(get_session),
                      _: User = Depends(get_current_user)):
    res = await session.execute(select(Alarm).order_by(Alarm.created_at.desc()).limit(5000))
    rows = []
    for a in res.scalars().all():
        if state and a.state != state: continue
        if severity and a.severity != severity: continue
        rows.append([
            a.created_at.isoformat(), a.severity, a.state,
            a.olt_name or "", a.object_label or "", a.type, a.message,
        ])
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["time", "severity", "state", "olt", "object", "type", "message"])
    w.writerows(rows)
    buf.seek(0)
    return StreamingResponse(buf, media_type="text/csv",
                              headers={"Content-Disposition": f"attachment; filename=alarms-{int(datetime.now(timezone.utc).timestamp())}.csv"})


@router.get("/{alarm_id}", response_model=AlarmOut)
async def get_alarm(alarm_id: int, session: AsyncSession = Depends(get_session),
                      _: User = Depends(get_current_user)):
    a = await session.get(Alarm, alarm_id)
    if not a: raise HTTPException(404, "Alarm not found")
    return _to_out(a)
