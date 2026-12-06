"""Symmetric encryption helpers for storing OLT/management credentials.

Uses Fernet from cryptography; the key is derived from JWT_SECRET if no
explicit CRYPTO_FERNET_KEY is provided. For production, set CRYPTO_FERNET_KEY
in .env (a 32-byte url-safe base64-encoded string).
"""
from __future__ import annotations
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _key() -> bytes:
    s = get_settings()
    if hasattr(s, "crypto_fernet_key") and s.crypto_fernet_key:           # type: ignore[attr-defined]
        return s.crypto_fernet_key.encode()
    # Derive from JWT secret (works but less rotation-friendly)
    return base64.urlsafe_b64encode(hashlib.sha256(s.jwt_secret.encode()).digest())


_f = None


def _fernet() -> Fernet:
    global _f
    if _f is None:
        _f = Fernet(_key())
    return _f


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        # Backward compat: legacy plaintext value
        return token
