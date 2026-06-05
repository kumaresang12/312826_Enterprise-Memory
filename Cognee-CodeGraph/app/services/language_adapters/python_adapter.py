"""Python source -> ParsedFile.

Uses tree-sitter-python via the shared ``LanguageAdapter`` base so
parse errors don't abort the file (tree-sitter recovers and we count
``ERROR`` nodes for diagnostics).

Extraction rules
----------------

* **Functions** — every ``function_definition`` or
  ``async_function_definition``. Methods inside classes are emitted
  with ``parent_class`` set; the symbol-resolution layer uses that
  to build ``ClassName.method`` qualified names.
* **Classes** — every ``class_definition``. Base classes are pulled
  from the ``argument_list`` (the part inside parens after the class
  name).
* **Imports** — both ``import a.b.c`` and ``from a.b import x, y``.
* **Calls** — every ``call`` whose function is a plain ``identifier``
  or an ``attribute`` whose tail identifier is a defined symbol.
  Bare names go into ``calls``; the resolver picks the best match.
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


# File-path patterns that strongly imply "this whole file is a test
# module". Symbols defined inside are flagged ``is_test=True`` even
# if their name doesn't start with ``test_`` (e.g. test fixture
# helpers shared across the test suite).
_TEST_FILE_PATTERNS = (
    "/tests/",
    "/test/",
    "tests/",
    "test/",
)


def _looks_like_test_file(relative_path: str) -> bool:
    """True when the path conventionally lives under a test tree."""
    rel = relative_path.replace("\\", "/")
    if any(part in rel for part in _TEST_FILE_PATTERNS):
        return True
    leaf = rel.rsplit("/", 1)[-1]
    return leaf.startswith("test_") or leaf.endswith("_test.py")


# Decorator left-hand sides we treat as "this is an HTTP route" when
# the decorator call's first string argument starts with ``/``. The
# tuple is intentionally short — only patterns we're confident about
# end up here.  ``app.api_route`` is included so generic FastAPI
# routes like ``@app.api_route("/x", methods=["GET"])`` are caught.
_ROUTE_DECORATOR_TAILS = {
    "get", "post", "put", "patch", "delete",
    "head", "options", "route", "api_route",
}


class PythonAdapter(LanguageAdapter):
    """Parser for ``.py`` files."""

    language_name = "python"
    grammar_name = "python"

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

        file_is_test = _looks_like_test_file(relative_path)

        # First pass: imports (top-level only — nested imports inside
        # functions are uncommon in well-structured code and we'd
        # over-count if we picked them up).
        for child in root.children:
            if child.type == "import_statement":
                pf.imports.extend(self._parse_import_statement(child, source_bytes))
            elif child.type == "import_from_statement":
                imp = self._parse_import_from(child, source_bytes)
                if imp is not None:
                    pf.imports.append(imp)

        # Second pass: classes + functions. ``_walk`` is pre-order so
        # a method inside a class is visited after its parent — we
        # use a stack of "currently-open class names" to tag methods
        # with their ``parent_class``.
        class_stack: list[str] = []
        # Pre-compute the ranges of every class so we know when to
        # pop the stack during the walk. Tree-sitter doesn't expose a
        # parent-on-exit hook; cheap workaround: a sorted list of
        # (start, end, name) and pop whenever the current node sits
        # past the class' end_byte.
        class_ranges: list[tuple[int, int, str]] = []
        for node in self._walk(root):
            if node.type == "class_definition":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                class_name = self._node_text(name_node, source_bytes)
                class_ranges.append((node.start_byte, node.end_byte, class_name))
                pf.classes.append(
                    self._build_class(node, source_bytes, class_name)
                )
            elif node.type in ("function_definition", "async_function_definition"):
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                func_name = self._node_text(name_node, source_bytes)
                parent = self._enclosing_class(node, class_ranges)
                symbol = self._build_function(
                    node, source_bytes, func_name, parent
                )
                self._tag_test_status(symbol, file_is_test)
                pf.functions.append(symbol)

                # Decorator-based detectors. The grammar exposes
                # decorators as children of the ENCLOSING
                # ``decorated_definition`` node, not the function
                # itself — but we can also find them by walking
                # back to the parent in source order. The simplest
                # reliable path: tree-sitter wraps decorated defs in
                # a parent ``decorated_definition`` whose children
                # include ``decorator`` nodes and then the
                # function_definition itself.
                self._collect_route_decorators(
                    node, source_bytes, func_name, pf
                )

        return pf

    # ── Imports ─────────────────────────────────────────────────

    def _parse_import_statement(self, node, source_bytes: bytes) -> list[ParsedImport]:
        """``import a, b.c`` -> one ParsedImport per dotted name."""
        results: list[ParsedImport] = []
        # ``import_statement`` has ``name:`` fields per child entry.
        for child in node.children:
            if child.type == "dotted_name":
                module = self._node_text(child, source_bytes)
                results.append(
                    ParsedImport(
                        module=module,
                        names=[module.rsplit(".", 1)[-1]],
                        line=child.start_point[0] + 1,
                    )
                )
            elif child.type == "aliased_import":
                # ``import a.b as c`` — record the original module so
                # the resolver can find the source file.
                inner = child.child_by_field_name("name")
                if inner is not None:
                    module = self._node_text(inner, source_bytes)
                    results.append(
                        ParsedImport(
                            module=module,
                            names=[module.rsplit(".", 1)[-1]],
                            line=child.start_point[0] + 1,
                        )
                    )
        return results

    def _parse_import_from(self, node, source_bytes: bytes) -> ParsedImport | None:
        """``from a.b import x, y`` -> one ParsedImport with names = [x, y]."""
        module_node = node.child_by_field_name("module_name")
        if module_node is None:
            return None
        module = self._node_text(module_node, source_bytes)
        names: list[str] = []
        # Walk children after the ``module_name``: ``import`` keyword,
        # then a series of ``dotted_name`` / ``aliased_import`` /
        # ``wildcard_import``.
        for child in node.children:
            if child.type == "dotted_name" and child is not module_node:
                names.append(self._node_text(child, source_bytes))
            elif child.type == "aliased_import":
                inner = child.child_by_field_name("name")
                if inner is not None:
                    names.append(self._node_text(inner, source_bytes))
            elif child.type == "wildcard_import":
                names.append("*")
        return ParsedImport(
            module=module,
            names=names,
            line=node.start_point[0] + 1,
        )

    # ── Classes and functions ───────────────────────────────────

    def _build_class(self, node, source_bytes: bytes, name: str) -> ParsedSymbol:
        start_line, end_line = self._line(node)
        bases: list[str] = []
        arg_list = node.child_by_field_name("superclasses")
        if arg_list is not None:
            for child in arg_list.children:
                if child.type in ("identifier", "attribute"):
                    bases.append(self._node_text(child, source_bytes))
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

    # ── Helpers ─────────────────────────────────────────────────

    @staticmethod
    def _enclosing_class(
        node, class_ranges: list[tuple[int, int, str]]
    ) -> str | None:
        """Return the innermost class containing this node, if any.

        ``class_ranges`` is appended-to in source order, so the
        innermost class is the LAST one whose byte range strictly
        contains the function. We scan from the end for O(k) per
        function where k is the open-class depth (almost always 1).
        """
        for start, end, name in reversed(class_ranges):
            if start <= node.start_byte and node.end_byte <= end:
                return name
        return None

    def _collect_calls(self, body_node, source_bytes: bytes) -> list[str]:
        """Pull every ``call`` invocation's bare callee name.

        We deliberately strip the receiver from ``obj.method()`` and
        keep just ``method`` — the symbol-resolution layer's
        name-based lookup is what produces the actual ``calls`` edge.
        That's a known limitation (overloaded method names produce
        ambiguous matches); flagged in the README.
        """
        out: list[str] = []
        for node in self._walk(body_node):
            if node.type != "call":
                continue
            func = node.child_by_field_name("function")
            if func is None:
                continue
            if func.type == "identifier":
                out.append(self._node_text(func, source_bytes))
            elif func.type == "attribute":
                attr = func.child_by_field_name("attribute")
                if attr is not None and attr.type == "identifier":
                    out.append(self._node_text(attr, source_bytes))
        return out

    # ── Test / API / Config detectors ───────────────────────────

    def _tag_test_status(
        self, symbol: ParsedSymbol, file_is_test: bool
    ) -> None:
        """Mark ``symbol`` as a test case if convention says so.

        We deliberately don't look at imports of ``pytest`` /
        ``unittest`` — name + path convention catches the same
        cases with zero risk of false positives on production code
        that just imports a test util for some reason.
        """
        if symbol.name.startswith("test_") or (
            file_is_test and symbol.name.startswith("test")
        ):
            symbol.is_test = True
            symbol.test_framework = "pytest"
            # ``test_validate_token`` -> "validate_token". The
            # resolver does the repo lookup; we just give it the
            # candidate name.
            if symbol.name.startswith("test_"):
                target = symbol.name[len("test_") :]
                if target:
                    symbol.test_target = target

    def _collect_config_reads(
        self, body_node, source_bytes: bytes
    ) -> list[str]:
        """Pull every ``os.environ`` / ``os.getenv`` key referenced.

        Detected shapes:

        * ``os.environ["X"]``                 — subscript on attribute
        * ``os.environ.get("X")``             — call on attribute
        * ``os.getenv("X")``                  — call on attribute
        * ``environ["X"]`` after a bare       — subscript on identifier
          ``from os import environ``
        * ``getenv("X")`` after a bare        — call on identifier
          ``from os import getenv``

        We don't follow alias renames (``import os as o``) — that's
        rare enough we accept the miss to keep this detector tiny.
        """
        keys: list[str] = []
        for node in self._walk(body_node):
            if node.type == "subscript":
                # ``os.environ["X"]`` -> value is attribute, subscript
                # is string.
                value = node.child_by_field_name("value")
                subscript = node.child_by_field_name("subscript")
                if value is None or subscript is None:
                    continue
                if not self._is_environ_access(value, source_bytes):
                    continue
                key = self._unwrap_string_literal(subscript, source_bytes)
                if key:
                    keys.append(key)
            elif node.type == "call":
                func = node.child_by_field_name("function")
                args = node.child_by_field_name("arguments")
                if func is None or args is None:
                    continue
                name = self._tail_identifier(func, source_bytes)
                if name not in ("getenv", "get"):
                    continue
                if name == "get" and not self._is_environ_access(
                    func.child_by_field_name("object")
                    if func.type == "attribute"
                    else None,
                    source_bytes,
                ):
                    continue
                # First positional argument should be the key.
                first_string = self._first_string_arg(args, source_bytes)
                if first_string:
                    keys.append(first_string)
        # Dedupe while preserving order — the symbol-table layer
        # also dedupes per (symbol, key) but doing it here keeps
        # the ParsedFile artifact tidy.
        seen: set[str] = set()
        return [k for k in keys if not (k in seen or seen.add(k))]

    def _is_environ_access(self, node, source_bytes: bytes) -> bool:
        """True when ``node`` represents ``os.environ`` or bare ``environ``."""
        if node is None:
            return False
        if node.type == "identifier":
            return self._node_text(node, source_bytes) == "environ"
        if node.type == "attribute":
            attr = node.child_by_field_name("attribute")
            obj = node.child_by_field_name("object")
            if (
                attr is not None
                and self._node_text(attr, source_bytes) == "environ"
                and obj is not None
                and obj.type == "identifier"
                and self._node_text(obj, source_bytes) == "os"
            ):
                return True
        return False

    def _tail_identifier(self, func_node, source_bytes: bytes) -> str | None:
        """Last identifier of a call's function expression.

        * ``foo()``         -> ``foo``
        * ``a.b.foo()``     -> ``foo``
        * ``a.foo()``       -> ``foo``
        """
        if func_node.type == "identifier":
            return self._node_text(func_node, source_bytes)
        if func_node.type == "attribute":
            attr = func_node.child_by_field_name("attribute")
            if attr is not None and attr.type == "identifier":
                return self._node_text(attr, source_bytes)
        return None

    @staticmethod
    def _unwrap_string_literal(node, source_bytes: bytes) -> str | None:
        """Return the string content of a ``string`` tree-sitter node."""
        if node is None or node.type != "string":
            return None
        # tree-sitter-python wraps the literal in start/end quote
        # ``string_start`` / ``string_end`` plus inner ``string_content``.
        for child in node.children:
            if child.type == "string_content":
                return LanguageAdapter._node_text(child, source_bytes)
        # Fallback for grammar versions that don't emit string_content.
        return LanguageAdapter._node_text(node, source_bytes).strip("\"'`")

    def _first_string_arg(
        self, args_node, source_bytes: bytes
    ) -> str | None:
        """First positional argument that is a string literal."""
        for child in args_node.children:
            if child.type == "string":
                return self._unwrap_string_literal(child, source_bytes)
        return None

    def _collect_route_decorators(
        self,
        func_node,
        source_bytes: bytes,
        func_name: str,
        pf: ParsedFile,
    ) -> None:
        """Walk decorators above ``func_node`` and emit ParsedApiRoute.

        Tree-sitter-python represents a decorated definition like::

            decorated_definition
              decorator
                call
                  attribute (app.get)
                  argument_list ("/x")
              function_definition
                ...

        We need the enclosing ``decorated_definition``. tree-sitter
        nodes carry a ``parent`` reference; we climb at most one
        level to find it.
        """
        parent = func_node.parent
        if parent is None or parent.type != "decorated_definition":
            return
        for child in parent.children:
            if child.type != "decorator":
                continue
            self._maybe_route_from_decorator(
                child, source_bytes, func_name, pf
            )

    def _maybe_route_from_decorator(
        self,
        decorator_node,
        source_bytes: bytes,
        func_name: str,
        pf: ParsedFile,
    ) -> None:
        """Translate one decorator into a ParsedApiRoute when it looks
        like an HTTP route.

        Decorators that don't match the framework patterns are
        ignored (e.g. ``@staticmethod``, ``@lru_cache``). The match
        is intentionally tight — better miss a route than mint a
        fake one.
        """
        # ``decorator`` -> ``call`` -> function (attribute/identifier)
        call_node = None
        for child in decorator_node.children:
            if child.type == "call":
                call_node = child
                break
        if call_node is None:
            return
        func = call_node.child_by_field_name("function")
        args = call_node.child_by_field_name("arguments")
        if func is None or args is None:
            return

        # Two shapes:
        #   1. ``app.get("/x")`` / ``router.post("/x")``
        #   2. ``app.route("/x", methods=["POST"])``
        tail = self._tail_identifier(func, source_bytes)
        if tail is None or tail.lower() not in _ROUTE_DECORATOR_TAILS:
            return

        # First positional argument should be a path string.
        path = self._first_string_arg(args, source_bytes)
        if not path or not path.startswith("/"):
            return

        # Default method = the decorator name (``get``, ``post``,
        # ``put``, …). For ``route`` / ``api_route`` look for a
        # ``methods=[...]`` keyword and use the first method name; if
        # absent, fall back to "*".
        method = tail.upper() if tail in {
            "get", "post", "put", "patch", "delete", "head", "options"
        } else "*"
        if method == "*":
            method = self._method_from_keyword_args(args, source_bytes) or "*"

        framework = "fastapi"  # also matches Starlette + APIRouter
        # Flask uses ``@app.route`` — same shape, different framework.
        if tail == "route":
            framework = "flask"

        pf.api_routes.append(
            ParsedApiRoute(
                http_method=method,
                route_path=path,
                handler_name=func_name,
                framework=framework,
                line=decorator_node.start_point[0] + 1,
                source_snippet=self._node_text(
                    decorator_node, source_bytes
                )[:300],
            )
        )

    def _method_from_keyword_args(
        self, args_node, source_bytes: bytes
    ) -> str | None:
        """Extract the first HTTP method from a ``methods=[...]`` kw.

        Returns ``"POST"`` for both ``methods=["POST"]`` and
        ``methods=("POST", "PUT")``. Falls back to ``None`` if the
        keyword is absent or the value isn't a list / tuple of
        strings.
        """
        for child in args_node.children:
            if child.type != "keyword_argument":
                continue
            kw_name = child.child_by_field_name("name")
            kw_value = child.child_by_field_name("value")
            if kw_name is None or kw_value is None:
                continue
            if self._node_text(kw_name, source_bytes) != "methods":
                continue
            if kw_value.type not in ("list", "tuple"):
                continue
            for inner in kw_value.children:
                if inner.type == "string":
                    text = self._unwrap_string_literal(inner, source_bytes)
                    if text:
                        return text.upper()
        return None
