"""/api/auth — login, me, refresh."""
from __future__ import annotations
import datetime as dt

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import (
    verify_password, create_access_token, decode_token, ROLE_VIEWER,
)
from app.core.deps import get_current_user
from app.db import get_session
from app.models.user import User
from app.models.metric import AuditLog
from app.schemas.auth import LoginIn, TokenOut, UserOut


router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
async def login(data: LoginIn, session: AsyncSession = Depends(get_session)):
    res = await session.execute(select(User).where(User.username == data.username))
    user = res.scalar_one_or_none()
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account disabled")
    user.last_login_at = dt.datetime.now(dt.timezone.utc)
    await session.add(AuditLog(actor=user.username, action="login"))
    await session.commit()
    s = get_settings()
    token = create_access_token(str(user.id), user.role_names)
    return TokenOut(
        access_token=token, expires_in=s.jwt_ttl_min * 60,
        user=UserOut(
            id=user.id, username=user.username, email=user.email,
            full_name=user.full_name, roles=user.role_names, is_active=user.is_active,
            last_login_at=user.last_login_at,
        )
    )


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return UserOut(
        id=user.id, username=user.username, email=user.email,
        full_name=user.full_name, roles=user.role_names, is_active=user.is_active,
        last_login_at=user.last_login_at,
    )


@router.post("/logout")
async def logout(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    await session.add(AuditLog(actor=user.username, action="logout"))
    await session.commit()
    return {"ok": True}


@router.post("/refresh", response_model=TokenOut)
async def refresh(token: str, session: AsyncSession = Depends(get_session)):
    """Refresh token from a previously issued JWT. Decodes, validates, and
    returns fresh TTL. Front-end should also re-fetch /me."""
    from app.models.user import User
    from sqlalchemy import select
    try:
        payload = decode_token(token)
    except Exception as e:
        raise HTTPException(status_code=401, detail=str(e))
    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=401, detail="invalid token payload")
    u = await session.get(User, int(user_id))
    if not u or not u.is_active:
        raise HTTPException(status_code=401, detail="user inactive")
    s = get_settings()
    fresh = create_access_token(str(u.id), u.role_names)
    return TokenOut(access_token=fresh, expires_in=s.jwt_ttl_min * 60,
                     user=UserOut(id=u.id, username=u.username,
                                  email=u.email, full_name=u.full_name,
                                  roles=u.role_names, is_active=u.is_active,
                                  last_login_at=u.last_login_at))
