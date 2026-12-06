"""Routers."""
from app.api.auth import router as auth_router
from app.api.devices import router as devices_router
from app.api.ports import router as ports_router
from app.api.onus import router as onus_router
from app.api.alarms import router as alarms_router
from app.api.metrics import router as metrics_router
from app.api.users import router as users_router
from app.api.ws import router as ws_router
from app.api.topology import router as topology_router

__all__ = [
    "auth_router", "devices_router", "ports_router", "onus_router",
    "alarms_router", "metrics_router", "users_router", "ws_router",
    "topology_router",
] 
