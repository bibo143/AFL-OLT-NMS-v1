"""Password hashing, JWT issuing/verification, RBAC."""
from __future__ import annotations
import datetime as dt
from typing import Iterable

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings


_pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(plain: str) -> str:
    return _pwd.hash(plain)


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return _pwd.verify(plain, hashed)
    except Exception:
        return False


def create_access_token(sub: str, roles: Iterable[str]) -> str:
    s = get_settings()
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": sub,
        "roles": list(roles),
        "iat": int(now.timestamp()),
        "exp": int((now + dt.timedelta(minutes=s.jwt_ttl_min)).timestamp()),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_alg)


def decode_token(token: str) -> dict:
    s = get_settings()
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_alg])


# Roles. Higher number = more power.
ROLE_VIEWER = "viewer"
ROLE_OPERATOR = "operator"
ROLE_ADMIN = "admin"

ROLE_RANK = {ROLE_VIEWER: 10, ROLE_OPERATOR: 30, ROLE_ADMIN: 60}


def has_role(user_roles: list[str], required: str) -> bool:
    need = ROLE_RANK.get(required, 0)
    return any(ROLE_RANK.get(r, 0) >= need for r in user_roles)


__all__ = [
    "hash_password", "verify_password",
    "create_access_token", "decode_token",
    "ROLE_VIEWER", "ROLE_OPERATOR", "ROLE_ADMIN",
    "has_role", "JWTError",
]
