"""/api/ws — WebSocket event stream.

Authenticated via ?token=<jwt>. Emits:
  {"topic": "alarms", "payload": {...}}
  {"topic": "metrics:<olt_id>", "payload": {...}}
"""
from __future__ import annotations
import asyncio
import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.core.security import decode_token
from app.services.events import bus


router = APIRouter(prefix="/api/ws", tags=["ws"])


@router.websocket("/events")
async def events(ws: WebSocket, token: str = Query(default="")):
    try:
        decode_token(token)
    except Exception:
        await ws.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    await ws.accept()
    a_q = await bus.subscribe("alarms")
    m_qs = []

    try:
        while True:
            # Receive pings / sub commands
            try:
                msg = await asyncio.wait_for(ws.receive_text(), timeout=10.0)
                if msg.startswith("sub_olt:"):
                    oid = int(msg.split(":", 1)[1])
                    m_qs.append((oid, await bus.subscribe(f"metrics:{oid}")))
                elif msg == "unsub_all":
                    for oid, q in m_qs:
                        bus.unsubscribe(f"metrics:{oid}", q)
                    m_qs.clear()
            except asyncio.TimeoutError:
                pass

            # Drain queues
            while True:
                try:
                    payload = a_q.get_nowait()
                    await ws.send_text(payload)
                except asyncio.QueueEmpty:
                    break
            for _, q in m_qs:
                while True:
                    try:
                        payload = q.get_nowait()
                        await ws.send_text(payload)
                    except asyncio.QueueEmpty:
                        break
    except WebSocketDisconnect:
        pass
    finally:
        bus.unsubscribe("alarms", a_q)
        for oid, q in m_qs:
            bus.unsubscribe(f"metrics:{oid}", q)
