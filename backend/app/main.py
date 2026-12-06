"""FastAPI app entry point."""
from __future__ import annotations
import asyncio
import logging
import sys
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.api import (
    auth_router, devices_router, ports_router, onus_router, alarms_router,
    metrics_router, users_router, ws_router, topology_router,
)
from app.collectors.scheduler import start_scheduler, stop_scheduler
from app.core.config import get_settings


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("olt.main")


async def _first_run_setup() -> None:
    """When running from a frozen .exe on first launch, ensure schema and
    admin exist so the user can immediately open a browser and log in."""
    from sqlalchemy import select
    from app.db import Base, SessionLocal, engine
    from app.core.security import hash_password, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER
    from app.models.user import User, Role

    s = get_settings()

    # 1. Create schema. We use Base.metadata.create_all rather than Alembic
    #    here because Alembic's env.py expects a fixed script location which
    #    may not survive PyInstaller bundling cleanly.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # 2. Bootstrap roles + admin user if absent.
    async with SessionLocal() as session:
        existing = (await session.execute(select(Role))).scalars().all()
        have = {r.name for r in existing}
        for n, r in [(ROLE_ADMIN, 60), (ROLE_OPERATOR, 30), (ROLE_VIEWER, 10)]:
            if n not in have:
                session.add(Role(name=n, rank=r))
        await session.flush()

        admin = (await session.execute(
            select(User).where(User.username == "admin"))).scalar_one_or_none()
        if not admin:
            admin = User(username="admin",
                         password_hash=hash_password("changeme"),
                         is_active=True)
            session.add(admin)
            await session.flush()
            admin.roles = list((await session.execute(select(Role))).scalars().all())
            log.warning("First-run: created default admin user "
                        "(username: admin, password: changeme). "
                        "CHANGE THIS IMMEDIATELY via the UI or /api/users.")
        # If running in the frozen exe (PyInstaller bundles main as __main__),
        # also write the resolved DB URL once to a settings.json next to the exe
        # so admins can see where data lives.
        try:
            frozen = getattr(sys, "_frozen_data_holder", None)
            if getattr(sys, "frozen", False):
                meta = Path(sys.executable).parent / "OLT-NMS-INSTANCE.json"
                meta.write_text(
                    f'{{"db_url": "{s.db_url}", "bind": "{s.app_host}:{s.app_port}"}}\n')
        except Exception as e:
            log.debug("meta-write skipped: %s", e)
        await session.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    log.info("Starting up OLT NMS")
    try:
        await _first_run_setup()
    except Exception as e:
        log.exception("First-run setup failed: %s", e)
        # Continue starting — UI may still come up; logs will explain why.
    start_scheduler()
    yield
    await stop_scheduler()
    log.info("Shutdown complete")


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title=s.app_name, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=s.app_cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth_router)
    app.include_router(devices_router)
    app.include_router(ports_router)
    app.include_router(onus_router)
    app.include_router(alarms_router)
    app.include_router(metrics_router)
    app.include_router(users_router)
    app.include_router(topology_router)
    app.include_router(ws_router)

    # Serve frontend SPA from src/ if it exists.
    spa_dir = Path(__file__).resolve().parents[2] / "src"
    if spa_dir.is_dir():
        app.mount("/static", StaticFiles(directory=spa_dir), name="static")

        @app.get("/", include_in_schema=False)
        async def _root():
            return FileResponse(spa_dir / "index.html")

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "service": s.app_name}

    return app


app = create_app()
