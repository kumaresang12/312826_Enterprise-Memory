"""Back-compat shim.

The implementation moved to ``server/backends/``. Existing imports
``from .upstream import get_upstream, UpstreamError`` keep working.

New code should prefer:
    from .backends import get_backend, BackendError
"""
from __future__ import annotations

from .backends import BackendError, get_backend, shutdown_backend

# Public aliases preserved for older callers
UpstreamError = BackendError
get_upstream = get_backend
shutdown_upstream = shutdown_backend

__all__ = [
    "UpstreamError", "get_upstream", "shutdown_upstream",
    "BackendError", "get_backend", "shutdown_backend",
]
