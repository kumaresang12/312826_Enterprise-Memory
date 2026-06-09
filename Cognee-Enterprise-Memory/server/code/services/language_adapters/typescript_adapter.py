"""TypeScript source -> ParsedFile.

Re-uses ``JavaScriptAdapter`` because the tree-sitter ``typescript``
and ``tsx`` grammars share node types with JS for everything we care
about (function_declaration, class_declaration, method_definition,
import_statement, call_expression, member_expression).

We sub-class only to swap the grammar name. We try ``tsx`` first and
fall back to ``typescript`` — both accept ``.ts``, ``tsx`` additionally
accepts JSX-in-TS, so the same adapter handles ``.ts`` AND ``.tsx``.
"""

from __future__ import annotations

import logging

from server.code.services.language_adapters.javascript_adapter import (
    JavaScriptAdapter,
)

logger = logging.getLogger(__name__)


class TypeScriptAdapter(JavaScriptAdapter):
    """Parser for ``.ts`` and ``.tsx`` files."""

    language_name = "typescript"
    # Prefer ``tsx`` grammar — it's a superset of ``typescript`` and
    # parses both ``.ts`` and ``.tsx``. ``_init_parser`` falls back to
    # the older ``typescript`` grammar if ``tsx`` isn't packaged.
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
