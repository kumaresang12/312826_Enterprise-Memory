"""Pluggable memory backend layer.

The router code only ever talks to a :class:`MemoryBackend`. The concrete
implementation (Cognee today, anything else tomorrow) is selected at
startup by the ``EM_MEMORY_BACKEND`` setting and instantiated by
:func:`get_backend`.

To add a new backend (e.g. LightRAG, GraphRAG, your own service):

    1. Create ``server/backends/mything.py`` with a class that subclasses
       :class:`MemoryBackend` and implements every abstract method.
    2. Register it in :data:`_REGISTRY` below.
    3. Set ``EM_MEMORY_BACKEND=mything`` in ``.env``.

No router / store / UI changes required.
"""
from __future__ import annotations

import abc
import logging
from typing import Any, Iterable

logger = logging.getLogger(__name__)


class BackendError(RuntimeError):
    """Raised when the backend returns a non-retryable error.

    ``status`` is an HTTP-style code so the router can pass it straight
    through to the client. Backends that don't speak HTTP should still
    pick a sensible code (404 not-found, 502 transport, etc.).
    """

    def __init__(self, status: int, detail: str):
        super().__init__(f"backend HTTP {status}: {detail[:240]}")
        self.status = status
        self.detail = detail


class MemoryBackend(abc.ABC):
    """The minimum surface every graph-RAG / memory backend must expose.

    Method names are deliberately verb-agnostic of any one vendor.
    Cognee calls them ``add / cognify / improve / visualize``; another
    vendor might call them ``ingest / build / refine / explore``. The
    adapter is responsible for mapping these verbs to its native API.
    """

    name: str = "abstract"

    # ── Lifecycle ─────────────────────────────────────────────────────
    @abc.abstractmethod
    async def close(self) -> None: ...

    # ── Dataset / collection plane ───────────────────────────────────
    @abc.abstractmethod
    async def list_datasets(self) -> list[dict[str, Any]]:
        """Return [{'name': str, 'id': str, ...}, ...]."""

    @abc.abstractmethod
    async def delete_dataset(self, dataset_name: str) -> bool:
        """Idempotent. Return False if the dataset didn't exist."""

    # ── Data plane ───────────────────────────────────────────────────
    @abc.abstractmethod
    async def add_files(
        self,
        dataset_name: str,
        files: Iterable[tuple[str, bytes, str]],
    ) -> dict[str, Any]:
        """``files`` = iterable of (filename, content_bytes, content_type)."""

    async def add_data_points(
        self,
        dataset_name: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
        *,
        run_summaries: bool = False,
    ) -> dict[str, Any]:
        """Write a pre-built structural graph (typed nodes + edges).

        Used by the ``/codify`` path: the caller parses a repo into JSON
        node/edge dicts and the backend persists them as a typed graph.
        Backends without a structural-write capability raise 501.
        """
        raise BackendError(
            501, f"{self.name} backend has no structural add_data_points"
        )

    # ── Graph-build plane ────────────────────────────────────────────
    @abc.abstractmethod
    async def cognify(self, dataset_name: str) -> dict[str, Any]:
        """Long-running. Build / refresh the knowledge graph."""

    async def improve(self, dataset_name: str) -> dict[str, Any]:
        """Optional refinement pass. Backends without this concept
        return ``{'status': 'skipped'}``."""
        return {"status": "skipped", "reason": f"{self.name} has no improve step"}

    async def search(
        self,
        dataset_name: str,
        query: str,
        *,
        query_type: str = "GRAPH_COMPLETION",
        top_k: int = 10,
        filters: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Optional semantic search over a dataset.

        Returns a list of chunk-like dicts: ``{'text', 'score', 'metadata'}``.
        """
        raise BackendError(501, f"{self.name} backend has no search endpoint")

    async def code_impact(
        self,
        dataset_name: str,
        target: dict[str, Any],
        depth: int = 3,
        max_nodes: int = 50,
    ) -> dict[str, Any]:
        """Optional reverse-edge code impact analysis over a repo dataset."""
        raise BackendError(501, f"{self.name} backend has no code impact endpoint")

    async def code_fix_plan(
        self,
        dataset_name: str,
        target: dict[str, Any] | None,
        intent: str,
        depth: int = 3,
        max_nodes: int = 50,
    ) -> dict[str, Any]:
        """Optional graph-evidenced fix planning over a repo dataset."""
        raise BackendError(501, f"{self.name} backend has no code fix-plan endpoint")

    # ── Retrieval plane ──────────────────────────────────────────────
    @abc.abstractmethod
    async def get_graph_json(self, dataset_name: str) -> dict[str, Any]:
        """Return ``{'subgraph': {'nodes': [...], 'edges': [...]}}``."""

    async def get_graph_html(self, dataset_name: str) -> str:
        """Optional. Default: render a tiny HTML wrapping get_graph_json."""
        raise BackendError(501, f"{self.name} has no HTML visualizer")


# ── Backend registry & factory ───────────────────────────────────────
_REGISTRY: dict[str, str] = {
    # name → "module:ClassName" (lazy-imported so missing deps don't break startup)
    "cognee": "server.backends.cognee:CogneeBackend",
    # "lightrag": "server.backends.lightrag:LightRAGBackend",
    # "graphrag": "server.backends.graphrag:GraphRAGBackend",
}

_instance: MemoryBackend | None = None


def _resolve(name: str) -> type[MemoryBackend]:
    spec = _REGISTRY.get(name)
    if not spec:
        raise BackendError(
            500, f"unknown backend {name!r}; registered: {sorted(_REGISTRY)}"
        )
    mod_path, cls_name = spec.split(":", 1)
    import importlib
    mod = importlib.import_module(mod_path)
    return getattr(mod, cls_name)


def get_backend() -> MemoryBackend:
    """Process-wide singleton — selected by ``settings.memory_backend``."""
    global _instance
    if _instance is None:
        from ..config import settings
        cls = _resolve(settings.memory_backend)
        logger.info("instantiating memory backend: %s (%s)", settings.memory_backend, cls.__name__)
        _instance = cls()
    return _instance


async def shutdown_backend() -> None:
    global _instance
    if _instance is not None:
        await _instance.close()
        _instance = None
