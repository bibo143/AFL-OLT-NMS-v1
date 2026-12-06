"""/api/users — admin CRUD."""
from __future__ import annotations
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.security import hash_password, ROLE_ADMIN, has_role, create_access_token
from app.core.deps import get_current_user, require_role
from app.db import get_session
from app.models.user import User, Role
from app.models.metric import AuditLog
from app.schemas.auth import UserOut, UserCreate


router = APIRouter(prefix="/api/users", tags=["users"])


def _to_out(u: User) -> UserOut:
    return UserOut(
        id=u.id, username=u.username, email=u.email, full_name=u.full_name,
        roles=u.role_names, is_active=u.is_active, last_login_at=u.last_login_at,
    )


async def _ensure_roles(session: AsyncSession, names: List[str]) -> list[Role]:
    if not names:
        return []
    existing = (await session.execute(select(Role).where(Role.name.in_(names)))).scalars().all()
    present = {r.name for r in existing}
    out = list(existing)
    for n in names:
        if n not in present:
            r = Role(name=n, rank={"viewer":10,"operator":30,"admin":60}.get(n, 10))
            session.add(r); out.append(r)
    await session.flush()
    return out


@router.get("", response_model=List[UserOut])
async def list_users(_: User = Depends(require_role(ROLE_ADMIN)),
                      session: AsyncSession = Depends(get_session)):
    res = await session.execute(select(User).order_by(User.id))
    return [_to_out(u) for u in res.scalars().all()]


@router.post("", response_model=UserOut)
async def create_user(payload: UserCreate,
                       actor: User = Depends(require_role(ROLE_ADMIN)),
                       session: AsyncSession = Depends(get_session)):
    res = await session.execute(select(User).where(User.username == payload.username))
    if res.scalar_one_or_none():
        raise HTTPException(409, "username taken")
    u = User(username=payload.username, email=payload.email, full_name=payload.full_name,
             password_hash=hash_password(payload.password), is_active=True)
    session.add(u)
    await session.flush()
    u.roles = await _ensure_roles(session, payload.roles)
    await session.add(AuditLog(actor=actor.username, action="user.create",
                                target=payload.username, details=str(payload.roles)))
    await session.commit()
    await session.refresh(u)
    return _to_out(u)


@router.put("/{user_id}", response_model=UserOut)
async def update_user(user_id: int, payload: UserCreate,
                       actor: User = Depends(require_role(ROLE_ADMIN)),
                       session: AsyncSession = Depends(get_session)):
    u = await session.get(User, user_id, options=[selectinload(User.roles)])
    if not u: raise HTTPException(404, "User not found")
    if payload.password:
        u.password_hash = hash_password(payload.password)
    u.email = payload.email
    u.full_name = payload.full_name
    u.roles = await _ensure_roles(session, payload.roles)
    await session.add(AuditLog(actor=actor.username, action="user.update",
                                target=u.username, details=str(payload.roles)))
    await session.commit()
    return _to_out(u)


@router.delete("/{user_id}")
async def delete_user(user_id: int, actor: User = Depends(require_role(ROLE_ADMIN)),
                       session: AsyncSession = Depends(get_session)):
    u = await session.get(User, user_id)
    if not u: raise HTTPException(404, "User not found")
    if u.id == actor.id: raise HTTPException(400, "cannot delete self")
    await session.delete(u)
    await session.add(AuditLog(actor=actor.username, action="user.delete", target=u.username))
    await session.commit()
    return {"ok": True}


@router.post("/{user_id}/disable")
async def disable_user(user_id: int, actor: User = Depends(require_role(ROLE_ADMIN)),
                        session: AsyncSession = Depends(get_session)):
    u = await session.get(User, user_id)
    if not u: raise HTTPException(404, "User not found")
    u.is_active = False
    await session.commit()
    return {"ok": True}
