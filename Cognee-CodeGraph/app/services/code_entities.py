"""Custom DataPoint subclasses for the richer code-aware ontology.

The architect's reference model calls for a graph that goes beyond
``File / Class / Function / Imports / Calls / Inherits`` (which we
already cover via ``cognee.shared.CodeGraphEntities``) and surfaces
three more deterministic concepts that show up in every modern
backend codebase:

* **Tests** — methods/functions that exercise application code. Used
  by the impact analyser to answer *"which tests should we re-run if
  we change X?"*
* **API routes** — HTTP endpoints exposed by the application. Used
  by the analyser to answer *"which user-facing endpoints touch X?"*
* **Config keys** — environment-variable / config lookups. Used to
  answer *"which symbols read this config knob?"* and *"which knobs
  must be set for this code path to work?"*

These are intentionally deterministic detections from tree-sitter
(decorators, annotations, filename patterns, well-known call shapes).
Pure-LLM extraction is left to ``cognee.cognify()`` which runs on top.

Each subclass follows the existing CodeGraphEntities pattern:

* Inherits from ``cognee.low_level.DataPoint`` (which is a pydantic
  BaseModel with a UUID id field, ``metadata`` dict, etc.).
* ``metadata.index_fields`` controls which fields cognee embeds for
  vector search. We index the most discriminating natural-language
  field per entity — the symbol path for tests, the route signature
  for endpoints, and the key name for config.
"""

from __future__ import annotations

from cognee.low_level import DataPoint


class TestSymbol(DataPoint):
    """A function or method that is a test case.

    Detected via one or both of:

    * ``language == "python"``: function name matches ``test_*`` OR
      the file path contains ``/tests/`` / ``/test/`` / ends with
      ``_test.py`` / ``test_*.py``.
    * ``language in {"javascript", "typescript"}``: file path contains
      ``.test.``, ``.spec.``, or sits under ``tests/`` / ``__tests__/``.
    * ``language == "java"``: method has a ``@Test`` annotation.

    ``tests_symbol`` is the qualified name of the *production* symbol
    the test most likely exercises — populated when the test name
    looks like ``test_<symbol>`` and a matching symbol exists in the
    repo. Otherwise None; the LLM still gets the test source via the
    ``tests`` edge so it can reason about coverage.
    """

    name: str
    qualified_name: str
    framework: str | None = None  # "pytest" | "jest" | "junit" | "vitest"
    file_path: str
    start_line: int = 0
    end_line: int = 0
    source_code: str = ""
    tests_symbol: str | None = None  # qualified name of symbol-under-test
    metadata: dict = {"index_fields": ["qualified_name"]}


class ApiRoute(DataPoint):
    """An HTTP endpoint exposed by application code.

    Detected from common framework signatures:

    * **Python**
        * FastAPI / Starlette: ``@app.get("/x")``, ``@router.post("/x")``,
          ``@app.api_route("/x", methods=["GET"])``
        * Flask: ``@app.route("/x", methods=["POST"])``
        * Django (URLConf-style ``path("/x", view)``) — V2 candidate;
          v1 covers decorator-based routing only.
    * **JS / TS**
        * Express: ``app.get("/x", handler)``, ``router.post(...)``
        * Koa / Hapi follow the same shape but use different verbs;
          we recognise the standard HTTP verb method names.
    * **Java**
        * Spring: ``@GetMapping("/x")``, ``@PostMapping``,
          ``@RequestMapping(value = "/x", method = RequestMethod.GET)``.
          Class-level ``@RequestMapping`` mount prefixes are prepended
          to method-level paths when both are present.

    The ``handler_symbol`` is the qualified name of the function/method
    that handles the route — resolved via the symbol-resolution layer
    so the ``serves`` edge points at a real FunctionDefinition node.
    """

    name: str  # short label, e.g. "GET /api/users/{id}"
    http_method: str  # "GET" | "POST" | "PUT" | "PATCH" | "DELETE" | "*"
    route_path: str  # "/api/users/{id}"
    framework: str | None = None  # "fastapi" | "flask" | "express" | "spring"
    handler_symbol: str | None = None  # qualified name of the handler
    file_path: str
    line: int = 0
    source_code: str = ""
    metadata: dict = {"index_fields": ["name"]}


class ConfigKey(DataPoint):
    """An environment variable or configuration key referenced by code.

    Detected from these patterns (all deterministic — no LLM call):

    * **Python**: ``os.environ["X"]``, ``os.environ.get("X")``,
      ``os.getenv("X")``, ``settings.X`` patterns are skipped (too
      noisy) — we only track explicit env reads in v1.
    * **JS / TS**: ``process.env.X`` and ``process.env["X"]``.
    * **Java**: ``@Value("${X}")`` annotations and
      ``System.getenv("X")``.

    ``key`` is unique per dataset — every site that reads the same
    key shares one ``ConfigKey`` node, with one ``reads_config`` edge
    per reader. The id is therefore deterministic from the key text
    (no namespacing across repos because the dataset itself scopes).
    """

    name: str  # same as key, here for cognee's display heuristics
    key: str
    metadata: dict = {"index_fields": ["key"]}
