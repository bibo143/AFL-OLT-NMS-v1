"""Topology graph builder.

Produces a hierarchical structure for the topology view:
  olt -> slot[*] -> port[*] -> splitter (virtual 1:N) -> onu[*]
"""
from __future__ import annotations
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.olt import OLT, OLTSlot
from app.models.port import Port
from app.models.onu import ONU


async def build_for_olt(session: AsyncSession, olt_id: int) -> dict[str, Any]:
    olt = await session.get(OLT, olt_id)
    if not olt:
        return {"olt": None, "nodes": [], "links": []}

    slots_res = await session.execute(
        select(OLTSlot).where(OLTSlot.olt_id == olt_id).order_by(OLTSlot.index)
    )
    slots = list(slots_res.scalars().all())

    ports_res = await session.execute(
        select(Port).where(Port.olt_id == olt_id).order_by(Port.slot_index, Port.idx)
    )
    ports = list(ports_res.scalars().all())

    nodes: list[dict] = [{
        "id": f"olt:{olt.id}",
        "kind": "olt",
        "label": olt.name,
        "meta": {"ip": olt.ip, "model": olt.model, "site": olt.site,
                  "uplink_state": olt.last_status or "unknown"},
    }]
    links: list[dict] = []

    for s in slots:
        s_id = f"slot:{olt.id}:{s.index}"
        nodes.append({"id": s_id, "kind": "slot", "label": f"Slot {s.index} {s.label}", "meta": {"index": s.index}})
        links.append({"source": f"olt:{olt.id}", "target": s_id})
        for p in ports:
            if p.slot_index != s.index:
                continue
            p_id = f"port:{p.id}"
            nodes.append({
                "id": p_id, "kind": "port", "label": p.label,
                "meta": {"state": p.state, "rx": p.rx_dbm, "tx": p.tx_dbm, "onu_count": p.onu_count, "idx": p.idx},
            })
            links.append({"source": s_id, "target": p_id})

            sp_id = f"split:{p.id}"
            if p.onu_count > 0:
                nodes.append({"id": sp_id, "kind": "splitter", "label": f"Splitter 1:{max(8,p.onu_count)}", "meta": {}})
                links.append({"source": p_id, "target": sp_id})

                onus_res = await session.execute(select(ONU).where(ONU.port_id == p.id).order_by(ONU.onu_index))
                for o in onus_res.scalars().all():
                    o_id = f"onu:{o.id}"
                    nodes.append({
                        "id": o_id, "kind": "onu", "label": o.serial,
                        "meta": {"index": o.onu_index, "status": o.status, "rx": o.rx_dbm, "name": o.name},
                    })
                    links.append({"source": sp_id, "target": o_id})

    return {"olt": olt.name, "nodes": nodes, "links": links}
