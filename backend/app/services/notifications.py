"""Notification fan-out: webhook, email, telegram."""
from __future__ import annotations
import asyncio
import logging
from typing import Any

import httpx

from app.core.config import get_settings

log = logging.getLogger("olt.notify")


async def notify(payload: dict[str, Any]) -> None:
    s = get_settings()
    jobs = []
    for url in s.alert_webhooks:
        jobs.append(_post_webhook(url, payload))
    if s.alert_telegram_token and s.alert_telegram_chat_id:
        jobs.append(_send_telegram(s.alert_telegram_token, s.alert_telegram_chat_id, payload))
    if jobs:
        results = await asyncio.gather(*jobs, return_exceptions=True)
        for r in results:
            if isinstance(r, Exception):
                log.warning("notify failure: %s", r)


async def _post_webhook(url: str, payload: dict) -> None:
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            r = await c.post(url, json=payload)
            if r.status_code >= 400:
                log.warning("webhook %s returned %s", url, r.status_code)
    except Exception as e:
        log.warning("webhook %s failed: %s", url, e)


async def _send_telegram(token: str, chat_id: str, payload: dict) -> None:
    text = (
        f"*OLT NMS {payload.get('action','event').upper()}*\n"
        f"Severity: {payload.get('severity','-')}\n"
        f"OLT: {payload.get('olt_name','-')}\n"
        f"Object: {payload.get('object_label','-')}\n"
        f"Message: {payload.get('message','-')}"
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        async with httpx.AsyncClient(timeout=5.0) as c:
            await c.post(url, json={"chat_id": chat_id, "text": text, "parse_mode": "Markdown"})
    except Exception as e:
        log.warning("telegram failed: %s", e)
