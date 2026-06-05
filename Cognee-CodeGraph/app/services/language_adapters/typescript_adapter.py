"""TypeScript source -> ParsedFile.

Re-uses ``JavaScriptAdapter`` because the tree-sitter ``typescript``
and ``tsx`` grammars share node types with JS for everything we care
about (function_declaration, class_declaration, method_definition,
import_statement, call_expression, member_expression).

We sub-class only to swap the grammar name. If a future change needs
TS-specific behaviour (decorators, type aliases, etc.) override
:meth:`parse` here without touching the JS adapter.

We also try ``typescript`` first and fall back to ``tsx`` — both
grammars accept ``.ts``, ``tsx`` additionally accepts JSX-in-TS.
That's why the same adapter handles ``.ts`` AND ``.tsx``.
"""

from __future__ import annotations

import logging

from app.services.language_adapters.javascript_adapter import (
    JavaScriptAdapter,
)

logger = logging.getLogger(__name__)


class TypeScriptAdapter(JavaScriptAdapter):
    """Parser for ``.ts`` and ``.tsx`` files."""

    language_name = "typescript"
    # Prefer ``tsx`` grammar — it's a superset of ``typescript`` and
    # parses both ``.ts`` and ``.tsx`` without needing two adapter
    # instances. ``_init_parser`` will fall back to the older
    # ``typescript`` grammar if ``tsx`` isn't packaged.
    grammar_name = "tsx"

    def _init_parser(self) -> None:
        # Try ``tsx`` first; on failure, retry with ``typescript``.
        try:
            super()._init_parser()
            if self._parser is not None:
                return
        except Exception:  # noqa: BLE001
            pass
        self.grammar_name = "typescript"
        super()._init_parser()
