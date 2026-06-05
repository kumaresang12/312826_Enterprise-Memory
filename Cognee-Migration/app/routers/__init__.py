"""Cognee-Migration HTTP routers."""

from app.routers.datasets import router as datasets_router
from app.routers.graph import router as graph_router
from app.routers.health import router as health_router
from app.routers.migrate import router as migrate_router
from app.routers.ui import router as ui_router

__all__ = [
    "datasets_router",
    "graph_router",
    "health_router",
    "migrate_router",
    "ui_router",
]
