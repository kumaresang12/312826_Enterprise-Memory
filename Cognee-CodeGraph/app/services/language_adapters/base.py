"""Base types for language adapters.

A language adapter takes raw source text + a relative file path and
returns a :class:`ParsedFile` — a flat description of what's inside
the file that the rest of the pipeline can turn into graph nodes and
edges without re-parsing.

Tree-sitter is the only parsing technology we use. Each language has
its own grammar but we share a thin helper layer here so adapters can
stay short.

Why not Python's ``ast`` for Python?
------------------------------------
Consistency. Using tree-sitter for everything means the pipeline
behaves the same way across languages, error recovery is identical
(tree-sitter never raises on a syntax error, it produces a partial
tree with ``ERROR`` nodes), and the graph schema doesn't have to
diverge per language. Python's ``ast`` would be 5% more accurate but
add a Python-only codepath we'd have to maintain forever.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Iterable, List, Tuple

logger = logging.getLogger(__name__)


# ── Dataclasses ────────────────────────────────────────────────────


@dataclass
class ParsedImport:
    """One import statement found in a source file.

    ``module`` is the raw text after ``from`` / ``import`` etc — the
    symbol-resolution layer turns it into a concrete file path. For
    JS/TS this is the string inside ``from "..."``; for Python it's
    the dotted path; for Java it's the FQN.

    ``names`` collects what was actually imported (the part to the
    right of ``import`` in Python / left of ``from`` in JS/TS). Used
    to populate the symbol table so a ``defined_in`` lookup for a
    re-exported symbol still works.
    """

    module: str
    names: List[str] = field(default_factory=list)
    line: int = 0


@dataclass
class ParsedSymbol:
    """A function or class definition.

    ``calls`` is a list of bare callee names (e.g. ``["foo", "bar"]``)
    seen in the body of this symbol. Symbol resolution does the
    actual fuzzy match against other definitions in the repo.

    ``bases`` is the list of base classes (for classes) — empty for
    functions.

    ``parent_class`` is set when the symbol is a method on a class.
    The pipeline uses it to namespace the method's qualified name as
    ``<file>::<ClassName>.<method_name>``.

    ``is_test`` is True when the symbol is recognised as a test
    case (name pattern, decorator, or annotation). The symbol-
    resolution layer turns this into a ``TestSymbol`` node + a
    ``tests`` edge pointing at the symbol under test.

    ``test_target`` is the bare name the test most likely exercises
    (e.g. ``"validate_token"`` for a ``test_validate_token``). The
    resolver does a repo-wide lookup the same way it resolves a
    call, so the ``tests`` edge ends up at a real production symbol.

    ``config_reads`` collects every env / config key the symbol body
    references — pulled out by per-language detectors so the symbol
    table can wire one ``reads_config`` edge per (symbol, key).
    """

    name: str
    kind: str  # "function" | "class"
    start_line: int
    end_line: int
    source_code: str
    calls: List[str] = field(default_factory=list)
    bases: List[str] = field(default_factory=list)
    parent_class: str | None = None
    is_test: bool = False
    test_framework: str | None = None
    test_target: str | None = None
    config_reads: List[str] = field(default_factory=list)


@dataclass
class ParsedApiRoute:
    """An HTTP endpoint discovered by an adapter.

    ``handler_name`` is the bare function/method name the route
    decorates (Python / Java) or that the route call references
    (Express). The symbol-resolution layer turns it into a qualified
    name + ``serves`` edge to the actual FunctionDefinition node.

    For Express, the handler is often inline (``app.get("/x", () => ...)``)
    — we set ``handler_name`` to ``None`` in that case and the
    resolver synthesises a "anonymous_handler_<line>" symbol so the
    route still hooks into the graph.
    """

    http_method: str  # "GET" | "POST" | …
    route_path: str
    handler_name: str | None
    framework: str
    line: int = 0
    source_snippet: str = ""


@dataclass
class ParsedFile:
    """Everything one source file contributes to the graph."""

    relative_path: str
    language: str  # "python" | "javascript" | "typescript" | "java"
    source_code: str
    imports: List[ParsedImport] = field(default_factory=list)
    functions: List[ParsedSymbol] = field(default_factory=list)
    classes: List[ParsedSymbol] = field(default_factory=list)
    api_routes: List[ParsedApiRoute] = field(default_factory=list)
    parse_errors: int = 0


# ── Adapter base ───────────────────────────────────────────────────


class LanguageAdapter:
    """Abstract base class for all language adapters.

    Subclasses load their tree-sitter language object in
    ``__init__`` and implement :meth:`parse` synchronously — parsing
    is CPU-bound and fast (single-digit ms per file), so we run it in
    a thread executor from the ingest pipeline rather than making
    every adapter async.

    The contract is intentionally narrow: one method, one return
    type. That keeps polyglot bug surface area predictable.
    """

    #: Human-readable language tag stored on every ``ParsedFile``
    #: and downstream ``CodeFile`` node.
    language_name: str = "unknown"

    #: tree-sitter grammar name, passed to ``tree_sitter_language_pack``.
    #: When None, ``_init_parser`` skips the load and ``parse`` raises.
    grammar_name: str | None = None

    def __init__(self) -> None:
        self._parser = None
        self._language = None
        self._init_parser()

    # ── Internal helpers ────────────────────────────────────────

    def _init_parser(self) -> None:
        """Lazily initialise tree-sitter for this language.

        We try ``tree_sitter_language_pack`` first (one wheel,
        precompiled, no native build step on Windows) and fall back
        to per-language packages if it isn't installed. Adapters with
        ``grammar_name = None`` (none ship today; placeholder for
        future grammar-free strategies) skip silently.
        """
        if self.grammar_name is None:
            return

        try:
            from tree_sitter_language_pack import get_parser  # type: ignore

            self._parser = get_parser(self.grammar_name)
            self._language = self._parser.language
            return
        except ImportError:
            logger.warning(
                "[ADAPTER/%s] tree_sitter_language_pack not installed; "
                "trying tree_sitter_languages as a fallback.",
                self.language_name,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "[ADAPTER/%s] tree_sitter_language_pack rejected "
                "grammar %r (%s) — trying tree_sitter_languages.",
                self.language_name,
                self.grammar_name,
                exc,
            )

        try:
            from tree_sitter_languages import get_parser  # type: ignore

            self._parser = get_parser(self.grammar_name)
            self._language = self._parser.language
        except Exception as exc:  # noqa: BLE001
            logger.error(
                "[ADAPTER/%s] could not load tree-sitter grammar %r: "
                "%s. parse() will raise on first call.",
                self.language_name,
                self.grammar_name,
                exc,
            )
            self._parser = None

    def _ensure_parser(self):
        if self._parser is None:
            raise RuntimeError(
                f"tree-sitter parser for {self.language_name!r} is not "
                f"available. Install ``tree-sitter-language-pack`` (or "
                f"``tree-sitter-languages``) in the cognee venv."
            )
        return self._parser

    # ── Source slice ────────────────────────────────────────────

    @staticmethod
    def _slice(source_bytes: bytes, start_byte: int, end_byte: int) -> str:
        """UTF-8 safe slice from the raw byte buffer.

        Tree-sitter reports byte offsets, not char offsets. Decoding
        with ``errors='replace'`` keeps a stray byte in a comment
        from blowing up the whole parse.
        """
        try:
            return source_bytes[start_byte:end_byte].decode(
                "utf-8", errors="replace"
            )
        except Exception:  # noqa: BLE001
            return ""

    # ── Walk helpers (used by subclasses) ──────────────────────

    @staticmethod
    def _walk(node) -> Iterable:
        """Pre-order traversal that yields every descendant node."""
        cursor = node.walk()
        reached_root = False
        while not reached_root:
            yield cursor.node
            if cursor.goto_first_child():
                continue
            if cursor.goto_next_sibling():
                continue
            retracing = True
            while retracing:
                if not cursor.goto_parent():
                    retracing = False
                    reached_root = True
                else:
                    if cursor.goto_next_sibling():
                        retracing = False

    @staticmethod
    def _count_errors(tree) -> int:
        """Count ``ERROR`` / ``MISSING`` nodes for diagnostics."""
        try:
            return sum(
                1
                for n in LanguageAdapter._walk(tree.root_node)
                if n.type == "ERROR" or n.is_missing
            )
        except Exception:  # noqa: BLE001
            return 0

    # ── Public API ──────────────────────────────────────────────

    def parse(self, relative_path: str, source: str) -> ParsedFile:
        """Parse one source file. Subclasses MUST override.

        Should never raise on bad input — tree-sitter recovers and
        returns a partial tree. If parsing genuinely fails, return
        an empty ``ParsedFile`` with ``parse_errors`` set so the
        ingestion pipeline can log + skip.
        """
        raise NotImplementedError

    # ── Tree-sitter helpers used by every subclass ──────────────

    @staticmethod
    def _node_text(node, source_bytes: bytes) -> str:
        return LanguageAdapter._slice(
            source_bytes, node.start_byte, node.end_byte
        )

    @staticmethod
    def _line(node) -> Tuple[int, int]:
        """Return ``(start_line, end_line)`` in 1-based numbering."""
        return (node.start_point[0] + 1, node.end_point[0] + 1)
