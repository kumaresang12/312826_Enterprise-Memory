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

These are intentionally deterministic detections from tree-sitter,
parsed Enterprise-Memory-side and shipped here as plain JSON. This
module just defines the ``DataPoint`` shapes so the wrapper endpoint
in :mod:`upstream_ext.code_router` can rebuild typed nodes before
handing them to ``add_data_points``.

Each subclass follows the existing CodeGraphEntities pattern:

* Inherits from ``cognee.low_level.DataPoint`` (a pydantic BaseModel
  with a UUID id field, ``metadata`` dict, etc.).
* ``metadata.index_fields`` controls which fields cognee embeds for
  vector search.
"""

from __future__ import annotations

from cognee.low_level import DataPoint


class TestSymbol(DataPoint):
    """A function or method that is a test case."""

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
    """An HTTP endpoint exposed by application code."""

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

    ``key`` is unique per dataset — every site that reads the same
    key shares one ``ConfigKey`` node, with one ``reads_config`` edge
    per reader. The id is deterministic from the key text (the dataset
    itself scopes the node).
    """

    name: str  # same as key, here for cognee's display heuristics
    key: str
    metadata: dict = {"index_fields": ["key"]}
