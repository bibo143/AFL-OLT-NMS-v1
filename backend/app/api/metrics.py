"""/api/metrics — time-series query."""
from __future__ import annotations
import datetime as dt
from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.deps import get_current_user
from app.db import get_session
from app.models.metric import MetricSample
from app.models.user import User
from app.schemas.metric import MetricPoint, MetricSeries


router = APIRouter(prefix="/api/metrics", tags=["metrics"])


def _bucket_secs(step_s: int) -> int:
    return max(1, int(step_s))


@router.get("", response_model=MetricSeries)
async def query(target_kind: str,
                 target_id: int,
                 metric: str,
                 since: dt.datetime,
                 until: dt.datetime | None = None,
                 step_s: int = Query(60),
                 session: AsyncSession = Depends(get_session),
                 _: User = Depends(get_current_user)):
    until = until or dt.datetime.now(dt.timezone.utc)
    res = await session.execute(
        select(MetricSample)
        .where(MetricSample.target_kind == target_kind,
                MetricSample.target_id == target_id,
                MetricSample.metric == metric,
                MetricSample.ts >= since,
                MetricSample.ts <= until)
        .order_by(MetricSample.ts)
    )
    samples = list(res.scalars().all())
    # Bucket-downsample in Python. For 7+ days prefer Timescale continuous agg.
    bucket = _bucket_secs(step_s)
    buckets: dict[int, list[float]] = {}
    for s in samples:
        ts = s.ts.replace(tzinfo=dt.timezone.utc) if s.ts.tzinfo is None else s.ts
        k = int(ts.timestamp()) // bucket
        buckets.setdefault(k * bucket, []).append(s.value)
    points = [
        MetricPoint(ts=dt.datetime.fromtimestamp(k, tz=dt.timezone.utc),
                     value=sum(vs) / len(vs))
        for k, vs in sorted(buckets.items()) if vs
    ]
    return MetricSeries(target_kind=target_kind, target_id=target_id,
                         metric=metric, points=points)
