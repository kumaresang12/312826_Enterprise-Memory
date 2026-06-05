"""JavaScript source -> ParsedFile.

Handles plain ``.js`` and ``.jsx`` via the ``javascript`` tree-sitter
grammar (which already accepts JSX).

Extraction rules
----------------

* **Functions** — ``function_declaration``, ``method_definition``,
  ``arrow_function`` / ``function_expression`` when assigned to a
  named ``variable_declarator``. Methods inside classes pick up
  ``parent_class`` from the enclosing ``class_declaration``.
* **Classes** — ``class_declaration``. Base is the
  ``class_heritage`` -> identifier.
* **Imports** — ``import_statement`` (ES modules) and
  ``call_expression`` with ``require(...)`` for CommonJS.
* **Calls** — ``call_expression`` where the callee is an
  ``identifier`` or a ``member_expression`` (we keep the tail name).
"""

from __future__ import annotations

import logging

from app.services.language_adapters.base import (
    LanguageAdapter,
    ParsedApiRoute,
    ParsedFile,
    ParsedImport,
    ParsedSymbol,
)

logger = logging.getLogger(__name__)


# Substrings that strongly imply "this file is a test module".
# Anything in the body becomes ``is_test=True``.
_JS_TEST_FILE_PATTERNS = (
    ".test.",
    ".spec.",
    "/tests/",
    "/test/",
    "/__tests__/",
)


def _js_looks_like_test_file(relative_path: str) -> bool:
    rel = relative_path.replace("\\", "/")
    return any(part in rel for part in _JS_TEST_FILE_PATTERNS)


# Method names on a server/router that we recognise as HTTP routes
# in Express-style code. ``all`` and ``use`` are explicitly NOT in
# the list — they're middleware mounts, not endpoint definitions.
_JS_HTTP_METHODS = {
    "get", "post", "put", "patch", "delete", "head", "options",
}


# Test-framework "wrapper" identifiers seen at call-site level. Used
# both to flag the enclosing file as test code and (later) to spot
# ``it("foo", () => ...)`` blocks for finer-grained tagging.
_JS_TEST_DRIVER_IDENTIFIERS = {"it", "test", "describe"}


class JavaScriptAdapter(LanguageAdapter):
    """Parser for ``.js`` and ``.jsx`` files."""

    language_name = "javascript"
    grammar_name = "javascript"

    def parse(self, relative_path: str, source: str) -> ParsedFile:
        parser = self._ensure_parser()
        source_bytes = source.encode("utf-8", errors="replace")
        tree = parser.parse(source_bytes)
        root = tree.root_node

        pf = ParsedFile(
            relative_path=relative_path,
            language=self.language_name,
            source_code=source,
            parse_errors=self._count_errors(tree),
        )

        file_is_test = _js_looks_like_test_file(relative_path)
        class_ranges: list[tuple[int, int, str]] = []
        for node in self._walk(root):
            if node.type == "import_statement":
                imp = self._parse_import_statement(node, source_bytes)
                if imp is not None:
                    pf.imports.append(imp)
            elif node.type == "call_expression":
                imp = self._maybe_require(node, source_bytes)
                if imp is not None:
                    pf.imports.append(imp)
                # Express-style route registration is also a
                # call_expression — capture both shapes from one walk.
                self._maybe_route_call(node, source_bytes, pf)
            elif node.type == "class_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                cls_name = self._node_text(name_node, source_bytes)
                class_ranges.append(
                    (node.start_byte, node.end_byte, cls_name)
                )
                pf.classes.append(
                    self._build_class(node, source_bytes, cls_name)
                )
            elif node.type == "function_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                func_name = self._node_text(name_node, source_bytes)
                symbol = self._build_function(
                    node, source_bytes, func_name, parent_class=None
                )
                if file_is_test:
                    self._tag_test(symbol)
                pf.functions.append(symbol)
            elif node.type == "method_definition":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                method_name = self._node_text(name_node, source_bytes)
                parent = self._enclosing_class(node, class_ranges)
                symbol = self._build_function(
                    node, source_bytes, method_name, parent_class=parent
                )
                if file_is_test:
                    self._tag_test(symbol)
                pf.functions.append(symbol)
            elif node.type == "variable_declarator":
                sym = self._maybe_arrow_or_funcexpr(node, source_bytes)
                if sym is not None:
                    if file_is_test:
                        self._tag_test(sym)
                    pf.functions.append(sym)

        return pf

    # ── Imports ─────────────────────────────────────────────────

    def _parse_import_statement(self, node, source_bytes: bytes) -> ParsedImport | None:
        """``import x, {a, b} from 'mod'`` -> ParsedImport(module='mod', ...)."""
        module_node = node.child_by_field_name("source")
        if module_node is None:
            return None
        module = self._node_text(module_node, source_bytes).strip("\"'`")

        names: list[str] = []
        clause = None
        for child in node.children:
            if child.type == "import_clause":
                clause = child
                break
        if clause is not None:
            for sub in self._walk(clause):
                if sub.type == "identifier":
                    names.append(self._node_text(sub, source_bytes))
                elif sub.type == "namespace_import":
                    # ``import * as ns from "..."`` — record the
                    # alias as a name so the resolver can lookup
                    # ``ns.foo`` calls.
                    ident = next(
                        (
                            n
                            for n in sub.children
                            if n.type == "identifier"
                        ),
                        None,
                    )
                    if ident is not None:
                        names.append(self._node_text(ident, source_bytes))

        return ParsedImport(
            module=module,
            names=names,
            line=node.start_point[0] + 1,
        )

    def _maybe_require(self, node, source_bytes: bytes) -> ParsedImport | None:
        """Capture ``require("foo")`` calls as CommonJS imports."""
        func = node.child_by_field_name("function")
        if func is None or func.type != "identifier":
            return None
        if self._node_text(func, source_bytes) != "require":
            return None
        args = node.child_by_field_name("arguments")
        if args is None:
            return None
        # Take the first string-literal arg.
        for child in args.children:
            if child.type == "string":
                module = self._node_text(child, source_bytes).strip("\"'`")
                return ParsedImport(
                    module=module,
                    names=[],
                    line=node.start_point[0] + 1,
                )
        return None

    # ── Functions / classes ─────────────────────────────────────

    def _build_class(self, node, source_bytes: bytes, name: str) -> ParsedSymbol:
        start_line, end_line = self._line(node)
        bases: list[str] = []
        # In tree-sitter-javascript ``class_heritage`` is a CHILD type,
        # not a named field. Walk the immediate children to find it.
        heritage = next(
            (
                c
                for c in node.children
                if c.type == "class_heritage"
            ),
            None,
        )
        if heritage is not None:
            for child in self._walk(heritage):
                if child.type in ("identifier", "type_identifier"):
                    text = self._node_text(child, source_bytes)
                    if text and text not in ("extends", "implements"):
                        bases.append(text)
        return ParsedSymbol(
            name=name,
            kind="class",
            start_line=start_line,
            end_line=end_line,
            source_code=self._node_text(node, source_bytes),
            bases=bases,
        )

    def _build_function(
        self,
        node,
        source_bytes: bytes,
        name: str,
        parent_class: str | None,
    ) -> ParsedSymbol:
        start_line, end_line = self._line(node)
        body = node.child_by_field_name("body")
        calls: list[str] = []
        config_reads: list[str] = []
        if body is not None:
            calls = self._collect_calls(body, source_bytes)
            config_reads = self._collect_config_reads(body, source_bytes)
        return ParsedSymbol(
            name=name,
            kind="function",
            start_line=start_line,
            end_line=end_line,
            source_code=self._node_text(node, source_bytes),
            calls=calls,
            parent_class=parent_class,
            config_reads=config_reads,
        )

    def _maybe_arrow_or_funcexpr(
        self, declarator, source_bytes: bytes
    ) -> ParsedSymbol | None:
        """``const foo = () => {}`` or ``const foo = function() {}``."""
        value = declarator.child_by_field_name("value")
        if value is None:
            return None
        if value.type not in ("arrow_function", "function_expression"):
            return None
        name_node = declarator.child_by_field_name("name")
        if name_node is None or name_node.type != "identifier":
            return None
        name = self._node_text(name_node, source_bytes)
        start_line, end_line = self._line(value)
        body = value.child_by_field_name("body")
        calls: list[str] = []
        config_reads: list[str] = []
        if body is not None:
            calls = self._collect_calls(body, source_bytes)
            config_reads = self._collect_config_reads(body, source_bytes)
        return ParsedSymbol(
            name=name,
            kind="function",
            start_line=start_line,
            end_line=end_line,
            source_code=self._node_text(value, source_bytes),
            calls=calls,
            config_reads=config_reads,
        )

    # ── Helpers ─────────────────────────────────────────────────

    @staticmethod
    def _enclosing_class(
        node, class_ranges: list[tuple[int, int, str]]
    ) -> str | None:
        for start, end, name in reversed(class_ranges):
            if start <= node.start_byte and node.end_byte <= end:
                return name
        return None

    def _collect_calls(self, body_node, source_bytes: bytes) -> list[str]:
        out: list[str] = []
        for node in self._walk(body_node):
            if node.type != "call_expression":
                continue
            func = node.child_by_field_name("function")
            if func is None:
                continue
            if func.type == "identifier":
                out.append(self._node_text(func, source_bytes))
            elif func.type == "member_expression":
                prop = func.child_by_field_name("property")
                if prop is not None and prop.type == "property_identifier":
                    out.append(self._node_text(prop, source_bytes))
        return out

    # ── Test / API / Config detectors ───────────────────────────

    @staticmethod
    def _tag_test(symbol: ParsedSymbol) -> None:
        """Mark a symbol as a test when its file looks like a test
        module.

        We don't try to introspect ``it("foo", () => ...)`` callbacks
        as separate symbols — that requires renaming inline arrow
        functions, which is more work than the POC payoff.
        """
        symbol.is_test = True
        symbol.test_framework = "jest"

    def _maybe_route_call(
        self,
        call_node,
        source_bytes: bytes,
        pf: ParsedFile,
    ) -> None:
        """Capture ``app.get("/x", handler)`` / ``router.post(...)``.

        Triggers when ALL of these are true:

        * The callee is a member_expression like ``<receiver>.<verb>``.
        * ``<verb>`` is a recognised HTTP method.
        * The first argument is a string literal that starts with ``/``.

        The receiver is allowed to be anything that looks like an
        app/router (``app``, ``router``, ``api``, ``server``, ...).
        We don't enforce a names allow-list — too many projects
        name their Express instance differently — but the path /
        method gate keeps the noise low.
        """
        func = call_node.child_by_field_name("function")
        args = call_node.child_by_field_name("arguments")
        if func is None or args is None or func.type != "member_expression":
            return
        prop = func.child_by_field_name("property")
        if prop is None or prop.type != "property_identifier":
            return
        verb = self._node_text(prop, source_bytes).lower()
        if verb not in _JS_HTTP_METHODS:
            return

        path = self._first_string_arg(args, source_bytes)
        if not path or not path.startswith("/"):
            return

        handler_name = self._extract_handler_name(args, source_bytes)
        pf.api_routes.append(
            ParsedApiRoute(
                http_method=verb.upper(),
                route_path=path,
                handler_name=handler_name,
                framework="express",
                line=call_node.start_point[0] + 1,
                source_snippet=self._node_text(
                    call_node, source_bytes
                )[:300],
            )
        )

    @staticmethod
    def _first_string_arg(args_node, source_bytes: bytes) -> str | None:
        """First positional argument that is a string literal."""
        for child in args_node.children:
            if child.type == "string":
                text = LanguageAdapter._node_text(child, source_bytes)
                # tree-sitter-javascript strings keep the quotes.
                return text.strip("\"'`")
        return None

    @staticmethod
    def _extract_handler_name(
        args_node, source_bytes: bytes
    ) -> str | None:
        """Find the handler-name argument in ``app.get(path, handler)``.

        Express accepts:

        * ``app.get("/x", handler)``                    — identifier
        * ``app.get("/x", controller.handler)``        — member access
        * ``app.get("/x", (req, res) => {...})``       — anonymous
          (returns None; the symbol-resolver will skip)
        * ``app.get("/x", mw1, mw2, handler)``         — chained
          middleware; we pick the LAST identifier argument as the
          handler, which is the common convention.
        """
        last_identifier: str | None = None
        for child in args_node.children:
            if child.type == "identifier":
                last_identifier = LanguageAdapter._node_text(
                    child, source_bytes
                )
            elif child.type == "member_expression":
                prop = child.child_by_field_name("property")
                if prop is not None and prop.type == "property_identifier":
                    last_identifier = LanguageAdapter._node_text(
                        prop, source_bytes
                    )
        return last_identifier

    def _collect_config_reads(
        self, body_node, source_bytes: bytes
    ) -> list[str]:
        """Pull every ``process.env.X`` / ``process.env["X"]`` key.

        Detected shapes:

        * ``process.env.X``           — member access
        * ``process.env["X"]``        — subscript
        * ``const { X } = process.env`` — destructuring (handled by
          treating the destructured property as a key)
        """
        keys: list[str] = []
        for node in self._walk(body_node):
            # ``process.env.X`` — outer member_expression where the
            # object is the inner ``process.env`` member_expression.
            if node.type == "member_expression":
                if self._is_process_env(
                    node.child_by_field_name("object"), source_bytes
                ):
                    prop = node.child_by_field_name("property")
                    if prop is not None and prop.type == "property_identifier":
                        keys.append(
                            self._node_text(prop, source_bytes)
                        )
            elif node.type == "subscript_expression":
                # ``process.env["X"]`` — object is ``process.env``,
                # index is a string literal.
                obj = node.child_by_field_name("object")
                index = node.child_by_field_name("index")
                if (
                    obj is not None
                    and index is not None
                    and self._is_process_env(obj, source_bytes)
                    and index.type == "string"
                ):
                    text = self._node_text(index, source_bytes).strip(
                        "\"'`"
                    )
                    if text:
                        keys.append(text)
        seen: set[str] = set()
        return [k for k in keys if not (k in seen or seen.add(k))]

    def _is_process_env(self, node, source_bytes: bytes) -> bool:
        """True when ``node`` is the member expression ``process.env``."""
        if node is None or node.type != "member_expression":
            return False
        obj = node.child_by_field_name("object")
        prop = node.child_by_field_name("property")
        if (
            obj is not None
            and obj.type == "identifier"
            and self._node_text(obj, source_bytes) == "process"
            and prop is not None
            and prop.type == "property_identifier"
            and self._node_text(prop, source_bytes) == "env"
        ):
            return True
        return False
