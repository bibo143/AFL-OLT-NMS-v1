"""In-process pub/sub for websocket push to the frontend."""
from __future__ import annotations
import asyncio
import json
from collections import defaultdict
from typing import Any


class EventBus:
    def __init__(self):
        self._subs: dict[str, list[asyncio.Queue]] = defaultdict(list)

    async def publish(self, topic: str, payload: Any) -> None:
        # Drop non-serializable parts early
        try:
            msg = json.dumps({"topic": topic, "payload": payload}, default=str)
        except Exception:
            msg = json.dumps({"topic": topic, "payload": str(payload)})
        dead: list[asyncio.Queue] = []
        for q in self._subs.get(topic, []):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._subs[topic].remove(q)

    async def subscribe(self, topic: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subs[topic].append(q)
        return q

    def unsubscribe(self, topic: str, q: asyncio.Queue) -> None:
        if q in self._subs.get(topic, []):
            self._subs[topic].remove(q)


bus = EventBus()


async def publish_alarm_change(kind: str, alarm_id: int, **extra):
    await bus.publish("alarms", {"kind": kind, "id": alarm_id, **extra})


async def publish_metric(olt_id: int, payload: dict):
    await bus.publish(f"metrics:{olt_id}", payload)
