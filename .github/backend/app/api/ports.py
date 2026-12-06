"""/api/ports — list, get, update admin state & thresholds."""
from __future__ import annotations
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import ROLE_OPERATOR
from app.core.deps import get_current_user, require_role
from app.db import get_session
from app.models.port import Port, PortThreshold
from app.models.user import User
from app.schemas.port import PortOut, ThresholdOut, ThresholdIn
from app.schemas.common import Message


router = APIRouter(prefix="/api/ports", tags=["ports"])


def _to_out(p: Port) -> PortOut:
    return PortOut(
        id=p.id, olt_id=p.olt_id, slot_index=p.slot_index, idx=p.idx,
        label=p.label, mode=p.mode,
        state=p.state, admin_state=p.admin_state,
        tx_dbm=p.tx_dbm, rx_dbm=p.rx_dbm, distance_km=p.distance_km,
        util_pct=p.util_pct, onu_count=p.onu_count,
        last_polled_at=p.last_polled_at.isoformat() if p.last_polled_at else None,
    )


@router.get("", response_model=List[PortOut])
async def list_ports(olt_id: int | None = None,
                      slot_index: int | None = None,
                      warn_only: bool = False,
                      session: AsyncSession = Depends(get_session),
                      _: User = Depends(get_current_user)):
    q = select(Port).order_by(Port.olt_id, Port.slot_index, Port.idx)
    if olt_id is not None:
        q = q.where(Port.olt_id == olt_id)
    if slot_index is not None:
        q = q.where(Port.slot_index == slot_index)
    res = await session.execute(q)
    ports = list(res.scalars().all())
    if warn_only:
        ports = [p for p in ports if p.state == "down" or (p.rx_dbm is not None and p.rx_dbm <= -27)]
    return [_to_out(p) for p in ports]


@router.get("/{port_id}", response_model=PortOut)
async def get_port(port_id: int, session: AsyncSession = Depends(get_session),
                    _: User = Depends(get_current_user)):
    p = await session.get(Port, port_id)
    if not p:
        raise HTTPException(404, "Port not found")
    return _to_out(p)


@router.put("/{port_id}", response_model=PortOut)
async def update_port(port_id: int, admin_state: str | None = None,
                        session: AsyncSession = Depends(get_session),
                        user: User = Depends(require_role(ROLE_OPERATOR))):
    p = await session.get(Port, port_id)
    if not p:
        raise HTTPException(404, "Port not found")
    if admin_state:
        p.admin_state = admin_state
        # Real-device admin state change would also push via collectors;
        # here we keep state as observed; an SNMP SET can be added later.
    await session.commit()
    await session.refresh(p)
    return _to_out(p)


@router.get("/{port_id}/threshold", response_model=ThresholdOut)
async def get_threshold(port_id: int, session: AsyncSession = Depends(get_session),
                         _: User = Depends(get_current_user)):
    p = await session.get(Port, port_id, with_for_update=False)
    if not p:
        raise HTTPException(404, "Port not found")
    t = p.threshold or PortThreshold(port_id=port_id)
    if not p.threshold:
        session.add(t); await session.commit(); await session.refresh(t)
    return ThresholdOut(port_id=p.id, rx_warn_dbm=t.rx_warn_dbm, rx_fail_dbm=t.rx_fail_dbm,
                         tx_warn_dbm=t.tx_warn_dbm, onu_low_warn=t.onu_low_warn)


@router.put("/{port_id}/threshold", response_model=ThresholdOut)
async def set_threshold(port_id: int, data: ThresholdIn,
                          session: AsyncSession = Depends(get_session),
                          user: User = Depends(require_role(ROLE_OPERATOR))):
    p = await session.get(Port, port_id)
    if not p:
        raise HTTPException(404, "Port not found")
    t = p.threshold or PortThreshold(port_id=port_id)
    t.rx_warn_dbm = data.rx_warn_dbm
    t.rx_fail_dbm = data.rx_fail_dbm
    t.tx_warn_dbm = data.tx_warn_dbm
    t.onu_low_warn = data.onu_low_warn
    session.add(t) if not p.threshold else None
    await session.commit()
    await session.refresh(t)
    return ThresholdOut(port_id=port_id, rx_warn_dbm=t.rx_warn_dbm, rx_fail_dbm=t.rx_fail_dbm,
                         tx_warn_dbm=t.tx_warn_dbm, onu_low_warn=t.onu_low_warn)
