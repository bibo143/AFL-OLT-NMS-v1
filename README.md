# OLT Monitoring Console — VSOL Mini 1600D

Single-tenant NMS (Network Management System) for VSOL Mini 1600D GPON OLTs.
Self-contained: a single-tenant FastAPI backend that polls OLTs over
SNMP (with Telnet CLI fallback), persists to PostgreSQL, and serves a
browser dashboard. RBAC, audit log, alarms, time-series.

```
src/                Frontend dashboard (vanilla HTML/CSS/JS — keep this!)
backend/            FastAPI + SQLAlchemy 2 (async) + Alembic
deploy/             Docker + docker-compose for one-command bring-up
docs/               MIB map and architecture notes
```

---

## What was originally delivered

The first iteration ships `src/index.html` + `src/data.js` as a
**simulator-only demo**: open `src/index.html` in a browser and the
fleet is randomly generated, ticking, with no backend needed.

This second iteration adds the production path:

- `backend/` is the real OLT NMS. Same UI, same views.
- The frontend auto-detects whether a backend is reachable (`/api/health`)
  and uses live data if so; otherwise falls back to the simulator so the
  UI still previews offline.

---

## Quick start (Docker, recommended)

Prereqs: Docker + Docker Compose.

```bash
cd deploy
docker compose up -d --build
# wait ~10s for postgres + api to come up
cd ..
# Bootstrap the admin user + a demo OLT entry:
docker compose -f deploy/docker-compose.yml exec api \
  python -m scripts.bootstrap --user admin --password 'ChangeMe!21' --demo
```

Open http://localhost:8000, sign in with `admin` / `ChangeMe!21`.
The demo OLT points at `10.10.0.2` with polling **disabled**. Edit it via
the UI to add the real IP, set SNMP community / Telnet password, then
enable polling.

---

## Manual install (Windows / macOS / Linux without Docker)

```bash
# 1. Pyenv / venv
python -m venv .venv && source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r backend/requirements.txt

# 2. Postgres (or any reachable instance)
createdb olt
# Update backend/.env DB_URL accordingly.

# 3. Run migrations + bootstrap
cd backend
alembic upgrade head
python -m scripts.bootstrap --user admin --password 'ChangeMe!21' --demo

# 4. Start API
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# 5. Open http://localhost:8000
```

---

## Architecture in one diagram

```
+--------------------+   REST + WS    +-------------------+
|  Dashboard         | <-----------> |  FastAPI backend  |
|  (src/)            |               |  app.main         |
+--------------------+               +---------+---------+
                                                 |
                          +----------------------+----------------------+
                          |                      |                      |
                   +------v------+        +------v------+        +------v------+
                   | collectors |        | services    |        | models      |
                   |  snmp_vsol |        | telemetry   |        | ORM tables  |
                   |  telnet_   |        | alarms      |        |             |
                   |  fallback  |        | topology    |        |             |
                   +------+-----+        +-------+-----+        +------+------+
                          |                       |                     |
                          +-------+   APScheduler |                     |
                                  |   (poll_all)  |                     |
                                  v               |                     |
                          polls real OLTs  ---+   |                     |
                                              |   v                     |
                                          +---+---+    queries          |
                                          | PG  |   <------------------+
                                          +-----+
```

See `docs/ARCHITECTURE.md` and `docs/VSOL_MIB_MAP.md` for details.

---

## Endpoints

| Method | URL | Description |
|---|---|---|
| POST | /api/auth/login | Username + password → JWT |
| GET  | /api/auth/me | Current user |
| GET  | /api/devices | List OLTs with counts |
| POST | /api/devices | Create OLT |
| PUT  | /api/devices/{id} | Update OLT |
| DELETE | /api/devices/{id} | Remove OLT |
| POST | /api/devices/{id}/test | Probe SNMP/sysDescr |
| POST | /api/devices/{id}/poll | Trigger immediate poll |
| GET  | /api/ports | List ports (filter by olt_id, slot_index, warn_only) |
| PUT  | /api/ports/{id} | Set admin_state |
| GET  | /api/ports/{id}/threshold | Get thresholds |
| PUT  | /api/ports/{id}/threshold | Set thresholds |
| GET  | /api/onus | List ONUs (with filters) |
| GET  | /api/alarms | List alarms (state, severity, olt_id) |
| POST | /api/alarms/ack | Acknowledge [ids] |
| POST | /api/alarms/clear | Clear [ids] |
| GET  | /api/alarms/export.csv | CSV export |
| GET  | /api/metrics?target_kind=olt|port|onu&target_id=…&metric=…&since=… | Time-series |
| GET  | /api/topology/{olt_id} | Hierarchical graph |
| GET  | /api/users | List users (admin) |
| POST | /api/users | Create user |
| WS   | /api/ws/events?token=... | Live alarm/metric push |

---

## VSOL Mini 1600D specifics

The collector (`backend/app/collectors/snmp_vsol.py`) uses public-enterprise
OIDs known to work on most firmwares (`1.3.6.1.4.1.37954.*` and
`1.3.6.1.4.1.34963.*`). The Telnet fallback parses the same `show …`
commands used by the web UI (`show port state`, `show port optical`,
`show onu info`, `show onu optical`). See `docs/VSOL_MIB_MAP.md` for exact
OID paths and CLI patterns.

If your OLT runs a custom firmware, edit the OID bases and collection
parsers — they're isolated in `backend/app/collectors/`.

---

## Roles

- `viewer` — read-only
- `operator` — can ack/clear alarms, edit thresholds, force polls
- `admin` — manage users, OLT inventory, settings

Default admin is created by the bootstrap script.

---

## Notifications (optional, edit `.env`)

- `ALERT_WEBHOOKS` — comma-separated URLs, payload is JSON
- `ALERT_TELEGRAM_TOKEN` + `ALERT_TELEGRAM_CHAT_ID` — markdown alerts
- `ALERT_EMAIL_*` — SMTP forward

---

## Testing locally without real OLTs

The frontend's built-in simulator (`src/data.js`) shows a randomly
generated fleet so you can verify the UI without any hardware.
With the backend running, the UI prefers real data.

---

## License

MIT.
