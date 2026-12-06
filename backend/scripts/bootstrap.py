"""Bootstrap script: creates the first admin user and (optionally) demo data.

Usage:
  cd backend
  python -m scripts.bootstrap --user admin --password 'ChangeMe!21' --email admin@example.com
"""
import argparse
import asyncio
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.security import hash_password, ROLE_ADMIN, ROLE_OPERATOR, ROLE_VIEWER
from app.db import Base, SessionLocal, engine
from app.models.user import User, Role
from app.models.olt import OLT


async def main(args):
    # Ensure schema exists. In real deployments use alembic upgrade head.
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with SessionLocal() as session:
        # roles
        existing = (await session.execute(select(Role))).scalars().all()
        have = {r.name for r in existing}
        for n, r in [(ROLE_ADMIN, 60), (ROLE_OPERATOR, 30), (ROLE_VIEWER, 10)]:
            if n not in have:
                session.add(Role(name=n, rank=r))
        await session.flush()

        # user
        u = (await session.execute(
            select(User).options(selectinload(User.roles))
            .where(User.username == args.user))).scalar_one_or_none()
        if not u:
            u = User(username=args.user, email=args.email,
                     full_name=args.full_name, password_hash=hash_password(args.password),
                     is_active=True)
            session.add(u)
            await session.flush()
        u.roles = list((await session.execute(select(Role))).scalars().all())
        await session.commit()
        print(f"user: {u.username} ready (admin role granted)")

        if args.demo:
            # Demo OLT pointing at a fake address; replace with real IP for actual polling.
            from app.core.crypto import encrypt
            o = OLT(
                name="OLT-DEMO-01", site="Lab", vendor="VSOL", model="Mini 1600D",
                ip="10.10.0.2", snmp_community=args.community, snmp_version="2c",
                management_user="admin",
                management_password_enc=encrypt("admin"), uplink_gbps=10.0,
                poll_enabled=False,
            )
            session.add(o); await session.commit()
            print("demo OLT created (poll_enabled=False). Edit its IP and enable to start polling.")


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument("--user", required=True)
    p.add_argument("--password", required=True)
    p.add_argument("--email", default=None)
    p.add_argument("--full-name", default=None)
    p.add_argument("--demo", action="store_true")
    p.add_argument("--community", default="public")
    return p.parse_args()


if __name__ == "__main__":
    asyncio.run(main(parse_args()))
