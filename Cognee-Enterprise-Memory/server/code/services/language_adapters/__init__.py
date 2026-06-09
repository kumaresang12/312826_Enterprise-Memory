"""Language-specific parsers that turn source files into ``ParsedFile``s.

The registry maps file extensions to adapter instances. ``get_adapter``
is the only public lookup function; everything else is implementation
detail.

Languages currently supported:

* Python — ``py``
* JavaScript — ``js`` / ``jsx``
* TypeScript — ``ts`` / ``tsx``
* Java — ``java``

To add a new language: create a sibling adapter module, instantiate it
in ``_build_registry()``, and append the new extensions.
"""

from __future__ import annotations

import logging
from typing import Dict

from server.code.services.language_adapters.base import (
    LanguageAdapter,
    ParsedApiRoute,
    ParsedFile,
    ParsedImport,
    ParsedSymbol,
)

logger = logging.getLogger(__name__)


_REGISTRY: Dict[str, LanguageAdapter] | None = None


def _build_registry() -> Dict[str, LanguageAdapter]:
    """Construct adapter instances on first use.

    Lazy so that importing this package doesn't pay tree-sitter's
    grammar-load cost just to satisfy a type check. Once built, the
    registry is cached for the process.
    """
    from server.code.services.language_adapters.python_adapter import (
        PythonAdapter,
    )
    from server.code.services.language_adapters.javascript_adapter import (
        JavaScriptAdapter,
    )
    from server.code.services.language_adapters.typescript_adapter import (
        TypeScriptAdapter,
    )
    from server.code.services.language_adapters.java_adapter import JavaAdapter

    py = PythonAdapter()
    js = JavaScriptAdapter()
    ts = TypeScriptAdapter()
    java = JavaAdapter()
    return {
        "py": py,
        "js": js,
        "jsx": js,
        "ts": ts,
        "tsx": ts,
        "java": java,
    }


def get_adapter(extension: str) -> LanguageAdapter | None:
    """Return the adapter for the given (lowercased) file extension.

    ``None`` when no adapter is registered — the caller should skip
    the file and (optionally) record it in the job's ``skipped`` list.
    """
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = _build_registry()
    return _REGISTRY.get(extension.lower())


def supported_extensions() -> list[str]:
    """List of file extensions for which we have an adapter."""
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = _build_registry()
    return sorted(_REGISTRY.keys())


__all__ = [
    "LanguageAdapter",
    "ParsedApiRoute",
    "ParsedFile",
    "ParsedImport",
    "ParsedSymbol",
    "get_adapter",
    "supported_extensions",
]
