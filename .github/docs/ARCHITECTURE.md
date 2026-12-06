# OLT NMS — architecture

## Modules

```
+-------------------+        +-------------------+        +------------------+
|   Frontend (src/) |  <-->  |  FastAPI backend  |  <-->  |  PostgreSQL      |
|   static SPA       |  WSS   |  app.main         |  async |  Timescale opt.  |
+-------------------+  REST  +---------+---------+        +------------------+
                                      |
                                      | APScheduler jobs
                                      v
                              +-------------------+
                              | Collector layer   |
                              |  SNMP / Telnet /  |
                              |  NETCONF (future) |
                              +-------------------+
```

## Data flow per poll cycle

1. The scheduler fires every `POLL_DEVICES_S` seconds.
2. `services.telemetry.CollectorService.poll_olt(olt_id)` runs.
3. SNMP attempt is first, bounded by `SNMP_TIMEOUT_S`.
4. If SNMP returns no usable ports, fall back to Telnet CLI scraping.
5. The polled `Port` / `ONU` objects are upserted in Postgres.
6. `MetricSample` rows are written for time-series.
7. Alarms are diffed against active rows and new alarms inserted, old
   ones auto-cleared if the condition no longer applies (handled by the
   sweeper; not yet auto-clear wired).
8. Changes are pushed to the websocket via `services.events.bus`.

## Write paths

- REST CRUD: routers in `app/api/`.
- Telemetry writes: `services/telemetry.py` only.
- Threshold rules: `services/alarms.py` (alert raise) + `api/ports.py` (override).

## Read paths

- Per-page snippets in `src/app.js` call REST endpoints
  (`/api/devices`, `/api/ports`, `/api/onus`, `/api/alarms`, `/api/metrics`).
- The websocket endpoint `/api/ws/events` is used for live alarm pushes.

## Security model

- JWT (HS256) with `JWT_TTL_MIN` expiry.
- Three roles: viewer, operator, admin. Router-level role guards via
  `core.deps.require_role(level)`.
- OLT management passwords are stored Fernet-encrypted
  (`app/core/crypto.py`), key derived from `JWT_SECRET` unless
  `CRYPTO_FERNET_KEY` is set explicitly.

## Scaling notes

- Single Postgres instance is fine for ~50 OLTs / 200k ONUs at 60s polling.
- Add `pg_partman` for `metric_samples` if retention > 30 days.
- For HA: run multiple replicas behind a load balancer; Postgres becomes
  the coordination point (alarms use `occurrences` for fan-out deduplication).
- Replace `MetricSample` rows with TimescaleDB hypertable for automatic
  downsampling — code already requests step-based aggregation in Python.
