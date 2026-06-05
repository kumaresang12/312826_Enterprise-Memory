"""Request bodies for Cognee-CodeGraph."""

from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field, SecretStr, field_validator


class IngestRequest(BaseModel):
    """Trigger a repo -> cognee-graph ingestion.

    Either ``github_url`` OR ``local_path`` must be provided; the
    other should be left ``None``. The endpoint validates this
    up-front so a malformed request doesn't poison a half-started job.
    """

    dataset_name: str = Field(
        ...,
        min_length=1,
        max_length=120,
        description=(
            "Human-readable cognee dataset name. Becomes the key used "
            "everywhere downstream (datasets list, /graph/data, "
            "Cognee-Service /search). Re-running with the same name "
            "appends into the existing dataset."
        ),
    )

    github_url: str | None = Field(
        default=None,
        description=(
            "HTTPS GitHub URL like https://github.com/org/repo. Cloned "
            "shallowly (depth=1) into the configured workspace before "
            "parsing. Authentication uses ``github_token`` from this "
            "request when present, then falls back to the "
            "``COGNEE_CODEGRAPH_GITHUB_TOKEN`` env var, then anonymous "
            "(public repos only)."
        ),
    )

    github_token: SecretStr | None = Field(
        default=None,
        description=(
            "Per-call GitHub Personal Access Token (classic or "
            "fine-grained) used to clone private repos. Overrides the "
            "``COGNEE_CODEGRAPH_GITHUB_TOKEN`` env var when set. Stored "
            "in memory only — never written to logs, the job report, "
            "or the response. Provide via the UI's PAT field or as a "
            "regular JSON string when calling the API directly."
        ),
        repr=False,
    )

    local_path: str | None = Field(
        default=None,
        description=(
            "Filesystem path to an already-checked-out repo. Used "
            "when the operator has a private clone or wants to iterate "
            "on parser tweaks without re-cloning every time."
        ),
    )

    branch: str | None = Field(
        default=None,
        description=(
            "Branch / tag / commit to check out after the clone. "
            "Ignored when ``local_path`` is supplied."
        ),
    )

    languages: List[str] | None = Field(
        default=None,
        description=(
            "Optional override of the file-extension allow-list. "
            "Accepted values: py, js, jsx, ts, tsx, java. ``None`` "
            "means 'use Settings.default_languages'."
        ),
    )

    paths: List[str] | None = Field(
        default=None,
        description=(
            "Optional subset of relative directories inside the repo "
            "to walk. Each path is matched as a prefix against the "
            "relative file path. ``None`` walks the whole repo (minus "
            "the default excludes)."
        ),
    )

    excludes: List[str] | None = Field(
        default=None,
        description=(
            "Extra directory names to skip during walk. Always merged "
            "with the built-in excludes (``.git``, ``node_modules``, "
            "``__pycache__``, ``dist``, ``build``, ``venv``, "
            "``.venv``)."
        ),
    )

    run_cognify: bool = Field(
        default=False,
        description=(
            "When True the ingest pipeline runs ``cognee.add()`` "
            "followed by ``cognee.cognify()`` on the same dataset "
            "after the deterministic tree-sitter ingest. This layers "
            "cognee's LLM-driven Entity / EntityType / TextSummary "
            "graph on top of our File/Class/Function structural graph "
            "so natural-language search becomes richer. Costs LLM "
            "credits proportional to source-code size — leave OFF "
            "until you've validated the structural ingest end-to-end."
        ),
    )

    @field_validator("languages", "paths", "excludes", mode="before")
    @classmethod
    def _normalise_list(cls, value: object) -> List[str] | None:
        """Accept lists OR comma-separated strings — handy for the UI."""
        if value is None:
            return None
        if isinstance(value, str):
            parts = [p.strip() for p in value.split(",")]
            parts = [p for p in parts if p]
            return parts or None
        if isinstance(value, (list, tuple)):
            parts = [str(v).strip() for v in value if str(v).strip()]
            return parts or None
        raise ValueError(
            "Expected a list of strings or a comma-separated string."
        )


class ImpactTarget(BaseModel):
    """How to identify the seed node(s) for an impact query.

    Three modes, in priority order:

    1. ``file`` + ``symbol`` — exact match against the symbol table.
    2. ``file`` only — all symbols defined in that file become seeds.
    3. ``description`` — free-text natural-language hint, resolved
       via vector search over ``CodeSummary_text``.

    Setting more than one mode is allowed — the analyzer tries exact
    -> file-only -> description until it finds at least one seed.
    """

    file: str | None = Field(
        default=None,
        description=(
            "Repo-relative file path (e.g. ``src/auth/login.py``). "
            "Case-sensitive — must match what the ingest pipeline "
            "stored on the ``CodeFile`` data point."
        ),
    )
    symbol: str | None = Field(
        default=None,
        description=(
            "Function or class name as it appears in source code. "
            "Combined with ``file`` for exact lookup."
        ),
    )
    description: str | None = Field(
        default=None,
        description=(
            "Free-text seed hint. Used when no file/symbol pair is "
            "supplied OR as a fallback if the file/symbol lookup misses."
        ),
    )


class ImpactRequest(BaseModel):
    """Body for ``POST /api/v1/code/impact``."""

    dataset_name: str = Field(..., min_length=1)
    target: ImpactTarget
    depth: int = Field(
        default=3,
        ge=1,
        le=8,
        description=(
            "Max BFS depth from each seed. Bigger numbers traverse "
            "further but pay for it in render time + LLM context."
        ),
    )
    max_nodes: int = Field(
        default=50,
        ge=5,
        le=200,
        description=(
            "Hard cap on subgraph size. Once the BFS hits this many "
            "distinct nodes the traversal stops. Keeps the rendered "
            "subgraph readable and the LLM prompt within budget."
        ),
    )


class FixPlanRequest(BaseModel):
    """Body for ``POST /api/v1/code/fix-plan``."""

    dataset_name: str = Field(..., min_length=1)
    target: ImpactTarget
    intent: str = Field(
        ...,
        min_length=3,
        max_length=4000,
        description=(
            "Free-text description of WHAT the user wants to do. The "
            "planner produces a plan that addresses this intent across "
            "every impacted file in the subgraph."
        ),
    )
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=50, ge=5, le=200)


class PrImpactRequest(BaseModel):
    """Body for ``POST /api/v1/code/pr-impact``.

    Lets the caller hand us a PR-like change set in one of three
    interchangeable shapes; the analyzer picks whichever is present
    in priority order:

    1. ``unified_diff`` — raw text in standard ``diff --git`` /
       ``@@`` format. Useful for "I already have the diff from a
       webhook" flows.
    2. ``local_path`` + ``base_ref`` + ``head_ref`` — git refs to
       diff against an existing local checkout. Uses
       ``git diff base..head -U0`` so the line numbers in the @@
       hunks are crisp.
    3. ``github_url`` + ``base_ref`` + ``head_ref`` — clones the repo
       (subject to the same caps as ``/ingest``) then diffs.

    Either way, the analyzer maps each changed hunk's line range to
    the overlapping FunctionDefinition / ClassDefinition node(s) and
    runs the same reverse-edge BFS as ``/impact`` from that seed
    set. The response is the union impact subgraph plus a per-file
    impacted-symbol breakdown.
    """

    dataset_name: str = Field(..., min_length=1)
    unified_diff: str | None = Field(
        default=None,
        description=(
            "Standard unified-diff text. Must contain ``diff --git`` "
            "headers OR per-file ``+++ b/<path>`` markers so the path "
            "can be recovered."
        ),
    )
    github_url: str | None = Field(
        default=None,
        description=(
            "Optional HTTPS GitHub URL. When set the service clones "
            "the repo (subject to ``CODEGRAPH_*`` caps) and runs git "
            "diff between ``base_ref`` and ``head_ref``."
        ),
    )
    github_token: SecretStr | None = Field(
        default=None,
        description=(
            "Per-call GitHub PAT used when cloning ``github_url`` for "
            "the diff. Overrides ``COGNEE_CODEGRAPH_GITHUB_TOKEN``. "
            "Ignored in ``unified_diff`` and ``local_path`` modes. "
            "Stored in memory only — never written to logs or the "
            "response."
        ),
        repr=False,
    )
    local_path: str | None = Field(
        default=None,
        description=(
            "Existing local checkout. Cheaper than cloning when "
            "iterating; the service runs ``git diff base..head -U0`` "
            "in that directory."
        ),
    )
    base_ref: str | None = Field(
        default=None,
        description=(
            "Base ref (branch / tag / SHA). Required when using "
            "github_url or local_path modes; ignored for unified_diff."
        ),
    )
    head_ref: str | None = Field(
        default=None,
        description=(
            "Head ref (branch / tag / SHA). Required when using "
            "github_url or local_path modes; ignored for unified_diff."
        ),
    )
    depth: int = Field(default=3, ge=1, le=8)
    max_nodes: int = Field(default=80, ge=5, le=300)
    include_tests: bool = Field(
        default=True,
        description=(
            "When False, TestSymbol nodes are pruned from the result "
            "subgraph and impacted-files list. Useful when the caller "
            "is asking 'which production code is at risk?' specifically."
        ),
    )
