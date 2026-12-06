"""/api/devices — OLT inventory CRUD + on-demand poll + test."""
from __future__ import annotations
import datetime as dt
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import ROLE_OPERATOR, has_role
from app.core.crypto import encrypt, decrypt
from app.core.deps import get_current_user, require_role
from app.db import get_session
from app.models.olt import OLT
from app.models.port import Port
from app.models.onu import ONU
from app.models.alarm import Alarm
from app.models.user import User
from app.schemas.olt import OLTIn, OLTOut, OLTTestOut
from app.schemas.common import Message
from app.collectors.snmp_vsol import SnmpVSOLCollector
from app.collectors.telnet_fallback import TelnetVSOLCollector
from app.services.telemetry import CollectorService
from app.services.events import publish_metric


router = APIRouter(prefix="/api/devices", tags=["devices"])


def _to_out(o: OLT, port_count: int = 0, onu_count: int = 0) -> OLTOut:
    return OLTOut(
        id=o.id, name=o.name, site=o.site, vendor=o.vendor, model=o.model,
        sw_version=o.sw_version, ip=o.ip, uplinks=[], uplink_gbps=o.uplink_gbps,
        poll_enabled=o.poll_enabled,
        last_polled_at=o.last_polled_at, last_status=o.last_status,
        last_error=o.last_error, slot_count=len(o.slots or []),
        port_count=port_count, onu_count=onu_count,
    )


@router.get("", response_model=List[OLTOut])
async def list_devices(session: AsyncSession = Depends(get_session),
                        _: User = Depends(get_current_user)):
    olts_res = await session.execute(select(OLT).order_by(OLT.name))
    olts = list(olts_res.scalars().all())
    out = []
    for o in olts:
        pc_res = await session.execute(select(func.count()).where(Port.olt_id == o.id))
        port_count = pc_res.scalar() or 0
        oc_res = await session.execute(
            select(func.count(ONU.id)).join(Port, ONU.port_id == Port.id)
            .where(Port.olt_id == o.id)
        )
        onu_count = oc_res.scalar() or 0
        out.append(_to_out(o, port_count, onu_count))
    return out


@router.post("", response_model=OLTOut)
async def create_device(data: OLTIn, session: AsyncSession = Depends(get_session),
                         user: User = Depends(require_role(ROLE_OPERATOR))):
    o = OLT(
        name=data.name, site=data.site, vendor=data.vendor, model=data.model,
        ip=data.ip,
        snmp_community=data.snmp_community, snmp_version=data.snmp_version,
        snmp_port=data.snmp_port,
        snmp_user=data.snmp_user, snmp_auth_key=data.snmp_auth_key,
        snmp_priv_key=data.snmp_priv_key,
        telnet_port=data.telnet_port, ssh_port=data.ssh_port,
        management_user=data.management_user,
        management_password_enc=encrypt(data.management_password) if data.management_password else None,
        uplink_gbps=data.uplink_gbps,
        poll_enabled=data.poll_enabled,
    )
    session.add(o)
    await session.commit()
    await session.refresh(o)
    return _to_out(o)


@router.get("/{olt_id}", response_model=OLTOut)
async def get_device(olt_id: int, session: AsyncSession = Depends(get_session),
                       _: User = Depends(get_current_user)):
    o = await session.get(OLT, olt_id, options=[selectinload(OLT.slots)])
    if not o:
        raise HTTPException(404, "OLT not found")
    pc_res = await session.execute(select(func.count()).where(Port.olt_id == o.id))
    oc_res = await session.execute(
        select(func.count(ONU.id)).join(Port, ONU.port_id == Port.id).where(Port.olt_id == o.id)
    )
    return _to_out(o, pc_res.scalar() or 0, oc_res.scalar() or 0)


@router.put("/{olt_id}", response_model=OLTOut)
async def update_device(olt_id: int, data: OLTIn, session: AsyncSession = Depends(get_session),
                         user: User = Depends(require_role(ROLE_OPERATOR))):
    o = await session.get(OLT, olt_id)
    if not o:
        raise HTTPException(404, "OLT not found")
    for k, v in data.model_dump(exclude_unset=False).items():
        if k == "management_password" and v:
            setattr(o, "management_password_enc", encrypt(v))
            continue
        if k == "management_password":
            continue
        setattr(o, k, v)
    await session.commit()
    await session.refresh(o)
    return _to_out(o)


@router.delete("/{olt_id}", response_model=Message)
async def delete_device(olt_id: int, session: AsyncSession = Depends(get_session),
                          user: User = Depends(require_role(ROLE_OPERATOR))):
    o = await session.get(OLT, olt_id)
    if not o:
        raise HTTPException(404, "OLT not found")
    await session.delete(o)
    await session.commit()
    return Message(msg="deleted")


@router.post("/{olt_id}/test", response_model=OLTTestOut)
async def test_device(olt_id: int, session: AsyncSession = Depends(get_session),
                        user: User = Depends(require_role(ROLE_OPERATOR))):
    o = await session.get(OLT, olt_id)
    if not o:
        raise HTTPException(404, "OLT not found")
    snmp = SnmpVSOLCollector(o.ip, o.snmp_community, o.snmp_version, o.snmp_port)
    r = await snmp.test()
    return OLTTestOut(ok=r.get("snmp_ok") is True, snmp_ok=r.get("snmp_ok", False),
                       system=r.get("system", {}), error=r.get("error"))


@router.post("/{olt_id}/poll")
async def poll_now(olt_id: int, session: AsyncSession = Depends(get_session),
                     user: User = Depends(require_role(ROLE_OPERATOR))):
    svc = CollectorService(session)
    return await svc.poll_olt(olt_id)
