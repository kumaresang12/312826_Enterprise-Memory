"""Java source -> ParsedFile.

Tree-sitter-java node kinds we look at:

* ``class_declaration``     -> ParsedSymbol(kind='class')
* ``method_declaration``    -> ParsedSymbol(kind='function') with
                               ``parent_class`` set
* ``import_declaration``    -> ParsedImport
* ``method_invocation``     -> bare callee name (``calls``)

Java has a *package* declaration that we don't currently turn into a
graph entity; the symbol-resolver matches imports via the FQN tail
which is enough for the POC. Same-package implicit imports are
resolved by name in the symbol table (we scan every file in the same
package directory).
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


# Spring annotations that mount a class onto a URL prefix. When a
# class is annotated with one of these, every method-level mapping
# inside concatenates the class-level path before its own.
_SPRING_CLASS_MOUNT_ANNOTATIONS = {"RequestMapping"}


# Spring method-level annotations and the HTTP verb they imply.
_SPRING_METHOD_ANNOTATIONS = {
    "GetMapping": "GET",
    "PostMapping": "POST",
    "PutMapping": "PUT",
    "PatchMapping": "PATCH",
    "DeleteMapping": "DELETE",
    "RequestMapping": "*",  # method extracted from value/method args
}


class JavaAdapter(LanguageAdapter):
    """Parser for ``.java`` files."""

    language_name = "java"
    grammar_name = "java"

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

        # Phase 1: gather class-level Spring mount prefixes so method
        # detectors can prepend them to method-level paths.
        class_mount_prefixes: dict[str, str] = {}

        class_ranges: list[tuple[int, int, str]] = []
        for node in self._walk(root):
            if node.type == "import_declaration":
                imp = self._parse_import(node, source_bytes)
                if imp is not None:
                    pf.imports.append(imp)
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
                prefix = self._class_mount_prefix(node, source_bytes)
                if prefix:
                    class_mount_prefixes[cls_name] = prefix
            elif node.type == "interface_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                iface_name = self._node_text(name_node, source_bytes)
                class_ranges.append(
                    (node.start_byte, node.end_byte, iface_name)
                )
                pf.classes.append(
                    self._build_class(
                        node, source_bytes, iface_name, kind_label="interface"
                    )
                )
            elif node.type == "method_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                method_name = self._node_text(name_node, source_bytes)
                parent = self._enclosing_class(node, class_ranges)
                symbol = self._build_function(
                    node, source_bytes, method_name, parent_class=parent
                )
                self._tag_test_from_annotations(symbol, node, source_bytes)
                pf.functions.append(symbol)
                self._collect_method_routes(
                    node,
                    source_bytes,
                    method_name=method_name,
                    parent_class=parent,
                    class_mount_prefixes=class_mount_prefixes,
                    pf=pf,
                )
            elif node.type == "constructor_declaration":
                name_node = node.child_by_field_name("name")
                if name_node is None:
                    continue
                ctor_name = self._node_text(name_node, source_bytes)
                parent = self._enclosing_class(node, class_ranges)
                pf.functions.append(
                    self._build_function(
                        node, source_bytes, ctor_name, parent_class=parent
                    )
                )

        return pf

    # ── Imports ─────────────────────────────────────────────────

    def _parse_import(self, node, source_bytes: bytes) -> ParsedImport | None:
        # ``import_declaration`` has children:
        #   ``import`` keyword | ``static`` (optional) | scoped or
        #   identifier name | ``.`` ``*`` (optional) | ``;``.
        # We just stringify the full FQN to keep this resilient to
        # grammar tweaks across tree-sitter-java versions.
        text = self._node_text(node, source_bytes).strip()
        if not text:
            return None
        # ``import a.b.C;`` -> ``a.b.C``
        # ``import static a.b.C.M;`` -> ``a.b.C.M``
        fqn = text.removeprefix("import").strip().rstrip(";").strip()
        if fqn.startswith("static "):
            fqn = fqn[len("static ") :].strip()
        if not fqn:
            return None
        # The "name" of the import is the last identifier (or ``*``).
        tail = fqn.rsplit(".", 1)[-1] if "." in fqn else fqn
        return ParsedImport(
            module=fqn,
            names=[tail] if tail else [],
            line=node.start_point[0] + 1,
        )

    # ── Class / function ────────────────────────────────────────

    def _build_class(
        self,
        node,
        source_bytes: bytes,
        name: str,
        kind_label: str = "class",
    ) -> ParsedSymbol:
        start_line, end_line = self._line(node)
        bases: list[str] = []
        superclass = node.child_by_field_name("superclass")
        if superclass is not None:
            for child in self._walk(superclass):
                if child.type == "type_identifier":
                    bases.append(self._node_text(child, source_bytes))
        interfaces = node.child_by_field_name("interfaces")
        if interfaces is not None:
            for child in self._walk(interfaces):
                if child.type == "type_identifier":
                    bases.append(self._node_text(child, source_bytes))
        return ParsedSymbol(
            name=name,
            kind=kind_label,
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
            config_reads = self._collect_config_reads(
                node, source_bytes
            )
        else:
            # Annotation-driven config reads (``@Value("${X}")``)
            # live on the method's modifiers, not its body.
            config_reads = self._collect_value_annotations(
                node, source_bytes
            )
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
        for start, end, name in reversed(class_ranges):
            if start <= node.start_byte and node.end_byte <= end:
                return name
        return None

    def _collect_calls(self, body_node, source_bytes: bytes) -> list[str]:
        out: list[str] = []
        for node in self._walk(body_node):
            if node.type != "method_invocation":
                continue
            # ``method_invocation`` has a ``name:`` field that's an
            # ``identifier``; that's the callee.
            name_node = node.child_by_field_name("name")
            if name_node is not None and name_node.type == "identifier":
                out.append(self._node_text(name_node, source_bytes))
        return out

    # ── Test / API / Config detectors ───────────────────────────

    def _tag_test_from_annotations(
        self,
        symbol: ParsedSymbol,
        method_node,
        source_bytes: bytes,
    ) -> None:
        """Mark a JUnit-/TestNG-style test method as a test case.

        Recognised:

        * ``@Test``                        — JUnit 4/5 + TestNG
        * ``@org.junit.Test`` etc.         — fully qualified form

        We don't try to parse parameterised tests
        (``@ParameterizedTest``) any differently — they're still
        tests.
        """
        for ann in self._annotations(method_node, source_bytes):
            tail = ann.rsplit(".", 1)[-1]
            if tail in {"Test", "ParameterizedTest", "RepeatedTest"}:
                symbol.is_test = True
                symbol.test_framework = "junit"
                # Methods named ``test_validate_token`` give a
                # candidate symbol-under-test; otherwise we leave
                # ``test_target`` unset.
                if symbol.name.startswith("test_"):
                    target = symbol.name[len("test_") :]
                    if target:
                        symbol.test_target = target
                return

    def _class_mount_prefix(
        self, class_node, source_bytes: bytes
    ) -> str | None:
        """Return the ``@RequestMapping("/x")`` prefix for a class,
        or None if absent.

        Spring lets you put a class-level mount on a controller; all
        method-level ``@*Mapping`` paths concatenate after it. We pull
        it out here once per class so the per-method route detector
        doesn't have to walk back up the AST.
        """
        for ann_name, args_node in self._iter_annotations_with_args(
            class_node, source_bytes
        ):
            if ann_name.rsplit(".", 1)[-1] not in _SPRING_CLASS_MOUNT_ANNOTATIONS:
                continue
            path = self._annotation_path_value(args_node, source_bytes)
            if path:
                return path
        return None

    def _collect_method_routes(
        self,
        method_node,
        source_bytes: bytes,
        *,
        method_name: str,
        parent_class: str | None,
        class_mount_prefixes: dict[str, str],
        pf: ParsedFile,
    ) -> None:
        """Inspect a method's annotations and emit any matched route."""
        class_prefix = (
            class_mount_prefixes.get(parent_class)
            if parent_class
            else None
        )
        for ann_name, args_node in self._iter_annotations_with_args(
            method_node, source_bytes
        ):
            tail = ann_name.rsplit(".", 1)[-1]
            verb = _SPRING_METHOD_ANNOTATIONS.get(tail)
            if verb is None:
                continue
            path = self._annotation_path_value(args_node, source_bytes)
            if path is None:
                # ``@GetMapping`` with no value -> serves the class
                # mount prefix as-is.
                path = ""
            if tail == "RequestMapping" and verb == "*":
                verb = (
                    self._method_from_annotation_args(args_node, source_bytes)
                    or "*"
                )
            full_path = self._concat_paths(class_prefix, path)
            if not full_path:
                continue
            pf.api_routes.append(
                ParsedApiRoute(
                    http_method=verb,
                    route_path=full_path,
                    handler_name=method_name,
                    framework="spring",
                    line=method_node.start_point[0] + 1,
                    source_snippet=(
                        f"@{tail} {full_path} -> "
                        f"{parent_class or '<top-level>'}.{method_name}"
                    ),
                )
            )

    def _collect_config_reads(
        self, method_node, source_bytes: bytes
    ) -> list[str]:
        """Collect config keys read from method modifiers + body.

        Sources:

        * ``@Value("${db.url}")`` on the method or its parameters /
          fields — captured via ``_collect_value_annotations``.
        * ``System.getenv("X")`` invocations inside the body.

        Returns the merged, deduped list.
        """
        keys: list[str] = self._collect_value_annotations(
            method_node, source_bytes
        )
        body = method_node.child_by_field_name("body")
        if body is None:
            return keys
        for node in self._walk(body):
            if node.type != "method_invocation":
                continue
            name_node = node.child_by_field_name("name")
            obj_node = node.child_by_field_name("object")
            args = node.child_by_field_name("arguments")
            if name_node is None or args is None:
                continue
            if self._node_text(name_node, source_bytes) != "getenv":
                continue
            # Optional: only when receiver is ``System``.
            if (
                obj_node is not None
                and obj_node.type == "identifier"
                and self._node_text(obj_node, source_bytes) != "System"
            ):
                continue
            for child in args.children:
                if child.type == "string_literal":
                    text = self._node_text(child, source_bytes).strip("\"")
                    if text:
                        keys.append(text)
                        break
        seen: set[str] = set()
        return [k for k in keys if not (k in seen or seen.add(k))]

    def _collect_value_annotations(
        self, method_node, source_bytes: bytes
    ) -> list[str]:
        """Pull config keys from ``@Value("${db.url}")`` annotations.

        Looks at the method itself and at every parameter (Spring
        supports ``@Value`` on individual parameters as well as on
        fields). The placeholder syntax is ``${name}`` with an
        optional default (``${name:default}``); we only keep the key
        portion.
        """
        keys: list[str] = []
        for ann_name, args_node in self._iter_annotations_with_args(
            method_node, source_bytes
        ):
            if ann_name.rsplit(".", 1)[-1] != "Value":
                continue
            raw = self._annotation_path_value(args_node, source_bytes)
            if not raw:
                continue
            key = self._extract_placeholder(raw)
            if key:
                keys.append(key)
        # Parameter-level annotations.
        formal_params = method_node.child_by_field_name("parameters")
        if formal_params is not None:
            for child in formal_params.children:
                if child.type != "formal_parameter":
                    continue
                for ann_name, args_node in self._iter_annotations_with_args(
                    child, source_bytes
                ):
                    if ann_name.rsplit(".", 1)[-1] != "Value":
                        continue
                    raw = self._annotation_path_value(args_node, source_bytes)
                    if not raw:
                        continue
                    key = self._extract_placeholder(raw)
                    if key:
                        keys.append(key)
        return keys

    # ── Annotation helpers ──────────────────────────────────────

    def _annotations(self, node, source_bytes: bytes) -> list[str]:
        """Return the annotation names found in a node's modifiers.

        Java attaches annotations as children of the ``modifiers``
        field of a declaration. Each is either ``annotation`` (with
        args) or ``marker_annotation`` (no args). Both expose a
        ``name`` field.
        """
        out: list[str] = []
        modifiers = self._modifiers_node(node)
        if modifiers is None:
            return out
        for child in modifiers.children:
            if child.type not in ("annotation", "marker_annotation"):
                continue
            name = child.child_by_field_name("name")
            if name is not None:
                out.append(self._node_text(name, source_bytes))
        return out

    def _iter_annotations_with_args(
        self, node, source_bytes: bytes
    ):
        """Yield ``(annotation_name, arguments_node)`` for ``node``.

        ``arguments_node`` is None for marker annotations.
        """
        modifiers = self._modifiers_node(node)
        if modifiers is None:
            return
        for child in modifiers.children:
            if child.type == "marker_annotation":
                name = child.child_by_field_name("name")
                if name is not None:
                    yield (self._node_text(name, source_bytes), None)
            elif child.type == "annotation":
                name = child.child_by_field_name("name")
                args = child.child_by_field_name("arguments")
                if name is not None:
                    yield (self._node_text(name, source_bytes), args)

    @staticmethod
    def _modifiers_node(node):
        """Return the ``modifiers`` child of a declaration (or None).

        tree-sitter-java sometimes puts modifiers under ``modifiers``
        field, other times as a same-named child sibling. We try
        both shapes to stay grammar-version-tolerant.
        """
        mods = node.child_by_field_name("modifiers")
        if mods is not None:
            return mods
        for child in node.children:
            if child.type == "modifiers":
                return child
        return None

    def _annotation_path_value(
        self, args_node, source_bytes: bytes
    ) -> str | None:
        """Extract the ``value`` or first positional string of an
        annotation argument list.

        Handles both ``@GetMapping("/x")`` and
        ``@GetMapping(value = "/x")``. Returns the raw string text
        without surrounding quotes; ``None`` if no string is found.
        """
        if args_node is None:
            return None
        for child in args_node.children:
            if child.type == "string_literal":
                return self._node_text(child, source_bytes).strip("\"")
            if child.type == "element_value_pair":
                key = child.child_by_field_name("key")
                value = child.child_by_field_name("value")
                if key is None or value is None:
                    continue
                key_name = self._node_text(key, source_bytes)
                if key_name not in ("value", "path"):
                    continue
                if value.type == "string_literal":
                    return self._node_text(value, source_bytes).strip("\"")
        return None

    def _method_from_annotation_args(
        self, args_node, source_bytes: bytes
    ) -> str | None:
        """Pull the HTTP method out of a ``@RequestMapping`` arg list.

        Recognises the common forms ``method = RequestMethod.POST``
        and ``method = {RequestMethod.GET, RequestMethod.POST}`` —
        for the array form we return the first method name.
        """
        if args_node is None:
            return None
        for child in args_node.children:
            if child.type != "element_value_pair":
                continue
            key = child.child_by_field_name("key")
            value = child.child_by_field_name("value")
            if (
                key is None
                or value is None
                or self._node_text(key, source_bytes) != "method"
            ):
                continue
            # Either a direct field_access (RequestMethod.GET) or an
            # element_value_array_initializer containing field_access
            # children.
            method_text = self._first_request_method(value, source_bytes)
            if method_text:
                return method_text
        return None

    def _first_request_method(self, value_node, source_bytes: bytes) -> str | None:
        for descendant in self._walk(value_node):
            if descendant.type == "field_access":
                field = descendant.child_by_field_name("field")
                if field is not None and field.type == "identifier":
                    return self._node_text(field, source_bytes)
        return None

    @staticmethod
    def _concat_paths(prefix: str | None, suffix: str) -> str:
        """Join class-level mount prefix with method-level path.

        Both are normalised so we never produce ``//x`` or drop a
        leading slash by accident.
        """
        pre = (prefix or "").rstrip("/")
        suf = (suffix or "").strip()
        if suf and not suf.startswith("/"):
            suf = "/" + suf
        joined = (pre + suf) if (pre or suf) else ""
        if joined and not joined.startswith("/"):
            joined = "/" + joined
        return joined

    @staticmethod
    def _extract_placeholder(raw: str) -> str | None:
        """``${db.url:default}`` -> ``db.url``; passthrough otherwise."""
        text = raw.strip()
        if text.startswith("${") and text.endswith("}"):
            inner = text[2:-1]
            if ":" in inner:
                inner = inner.split(":", 1)[0]
            inner = inner.strip()
            if inner:
                return inner
        # Bare keys like ``db.url`` are still useful for ``@Value("db.url")``
        # but Spring strongly recommends placeholders — treat anything
        # without ``${}`` as "not a placeholder" to avoid noise.
        return None
