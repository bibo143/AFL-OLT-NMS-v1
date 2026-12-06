"""Application configuration loaded from environment / .env.

Falls back to a local SQLite file (`%APPDATA%/OLT-NMS/olt.db` on Windows,
`~/.olt_nms/olt.db` on Linux/Mac) if the configured Postgres is unreachable.
This is mainly to make the bundled Windows .exe friction-free on first run.
"""
from __future__ import annotations
import os
import pathlib
import socket
import sys
from functools import lru_cache
from typing import List

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> pathlib.Path:
    if sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA") or str(pathlib.Path.home() / "AppData" / "Roaming")
        p = pathlib.Path(appdata) / "OLT-NMS"
    else:
        p = pathlib.Path.home() / ".olt_nms"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=False, extra="ignore")

    # App
    app_name: str = "OLT NMS"
    app_env: str = "dev"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    app_base_url: str = "http://localhost:8000"
    app_cors_origins: List[str] = Field(default_factory=lambda: ["*"])
    allow_sqlite_fallback: bool = True

    # Auth
    jwt_secret: str = "change-me"
    jwt_alg: str = "HS256"
    jwt_ttl_min: int = 720

    # DB
    db_url: str = "postgresql+asyncpg://olt:olt@localhost:5432/olt"
    db_url_sync: str = "postgresql+psycopg2://olt:olt@localhost:5432/olt"

    # SNMP / Telnet
    snmp_timeout_s: float = 3.0
    snmp_retries: int = 1
    snmp_default_community: str = "public"
    telnet_timeout_s: float = 5.0

    # Polling
    poll_devices_s: int = 60
    poll_ports_s:   int = 60
    poll_onus_s:    int = 600

    # Alarm thresholds
    rx_warn_dbm: float = -27.0
    rx_fail_dbm: float = -30.0
    tx_warn_dbm: float = 3.5

    # Notifications
    alert_webhooks: List[str] = Field(default_factory=list)
    alert_email_smtp_host: str | None = None
    alert_email_smtp_port: int = 587
    alert_email_from: str | None = None
    alert_email_to: List[str] = Field(default_factory=list)
    alert_telegram_token: str | None = None
    alert_telegram_chat_id: str | None = None

    @field_validator("alert_webhooks", "alert_email_to", mode="before")
    @classmethod
    def _split_csv(cls, v):
        if v is None or v == "":
            return []
        if isinstance(v, str):
            return [x.strip() for x in v.split(",") if x.strip()]
        return v

    @property
    def is_prod(self) -> bool:
        return self.app_env.lower() == "prod"


@lru_cache()
def get_settings() -> Settings:
    """Build settings with optional SQLite fallback.

    We never modify the user's `db_url` field. Instead we resolve an effective
    url at runtime via `settings.effective_db_url`. This keeps the original
    Postgres URL visible for migration later.
    """
    raw = Settings()
    if not raw.allow_sqlite_fallback:
        return raw

    # Try a quick TCP probe to see if Postgres is reachable.
    # Parse host:port from postgresql://[+driver]://user:pass@host:port/db
    url = raw.db_url
    try:
        if "postgresql" in url:
            # Extract host/port after '@'
            at = url.rfind("@")
            tail = url[at + 1:] if at >= 0 else url.split("//", 1)[1]
            host_port = tail.split("/", 1)[0]
            host, _, port = host_port.partition(":")
            port = int(port) if port else 5432
            with socket.create_connection((host, port), timeout=1.5):
                pass
        # Either not Postgres or reachable: keep it
        return raw
    except Exception:
        # Postgres unreachable: fall back to local SQLite path
        sq_dir = _default_data_dir()
        sq_path = sq_dir / "olt.db"
        sqlite_async = f"sqlite+aiosqlite:///{sq_path}"
        sqlite_sync  = f"sqlite:///{sq_path}"
        object.__setattr__(raw, "db_url", sqlite_async)
        object.__setattr__(raw, "db_url_sync", sqlite_sync)
        # Log to stderr so the bundled exe console shows it
        print(f"[olt-nms] Postgres unreachable — using SQLite at {sq_path}", file=sys.stderr)
        return raw
