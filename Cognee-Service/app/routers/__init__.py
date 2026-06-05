"""Cognee Service routers."""

from app.routers.datasets import router as datasets_router
from app.routers.graph import router as graph_router
from app.routers.health import router as health_router
from app.routers.search import router as search_router

__all__ = [
    "datasets_router",
    "graph_router",
    "health_router",
    "search_router",
]
