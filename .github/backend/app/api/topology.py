"""/api/topology — graph for visualization."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db import get_session
from app.models.user import User
from app.services.topology import build_for_olt


router = APIRouter(prefix="/api/topology", tags=["topology"])


@router.get("/{olt_id}")
async def topology(olt_id: int, session: AsyncSession = Depends(get_session),
                    _: User = Depends(get_current_user)):
    g = await build_for_olt(session, olt_id)
    if not g.get("olt"):
        raise HTTPException(404, "OLT not found")
    return g


# We also expose the topology builder for the OLT list page
@router.get("")
async def topology_index(olt_id: int, session: AsyncSession = Depends(get_session),
                          _: User = Depends(get_current_user)):
    return await build_for_olt(session, olt_id)
