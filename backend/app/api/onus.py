"""/api/onus — list with filters + drill-down."""
from __future__ import annotations
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db import get_session
from app.models.port import Port
from app.models.onu import ONU
from app.models.user import User
from app.schemas.onu import ONUOut


router = APIRouter(prefix="/api/onus", tags=["onus"])


def _to_out(o: ONU) -> ONUOut:
    return ONUOut(
        id=o.id, port_id=o.port_id, onu_index=o.onu_index, serial=o.serial,
        name=o.name, description=o.description, vendor=o.vendor, model=o.model,
        rx_dbm=o.rx_dbm, status=o.status, up_mbps=o.up_mbps, down_mbps=o.down_mbps,
        online_at=o.online_at, last_polled_at=o.last_polled_at,
    )


@router.get("", response_model=list[ONUOut])
async def list_onus(port_id: Optional[int] = None,
                     olt_id: Optional[int] = None,
                     status: Optional[str] = None,
                     q: Optional[str] = None,
                     limit: int = Query(200, le=2000),
                     offset: int = Query(0, ge=0),
                     session: AsyncSession = Depends(get_session),
                     _: User = Depends(get_current_user)):
    stmt = select(ONU).order_by(ONU.id.desc()).limit(limit).offset(offset)
    if port_id:
        stmt = stmt.where(ONU.port_id == port_id)
    if olt_id:
        stmt = stmt.join(Port, ONU.port_id == Port.id).where(Port.olt_id == olt_id)
    if status:
        stmt = stmt.where(ONU.status == status)
    if q:
        like = f"%{q}%"
        stmt = stmt.where((ONU.serial.ilike(like)) | (ONU.name.ilike(like)) | (ONU.description.ilike(like)))
    res = await session.execute(stmt)
    return [_to_out(o) for o in res.scalars().all()]


@router.get("/{onu_id}", response_model=ONUOut)
async def get_onu(onu_id: int, session: AsyncSession = Depends(get_session),
                   _: User = Depends(get_current_user)):
    o = await session.get(ONU, onu_id)
    if not o:
        raise HTTPException(404, "ONU not found")
    return _to_out(o)
