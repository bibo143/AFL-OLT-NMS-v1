"""Auth DTOs."""
from __future__ import annotations
import datetime as dt
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class LoginIn(BaseModel):
    username: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserOut(BaseModel):
    id: int
    username: str
    email: Optional[str] = None
    full_name: Optional[str] = None
    roles: List[str] = []
    is_active: bool
    last_login_at: Optional[dt.datetime] = None


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    roles: List[str] = []


TokenOut.model_rebuild()
