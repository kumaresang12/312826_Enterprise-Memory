"""PR / diff impact analysis.

Pipeline:

1. Resolve the diff text — from a raw unified diff, from a local
   git checkout, or by cloning the repo and running ``git diff
   base..head``.
2. Parse the diff into ``ChangedHunk`` records (one per +++/@@ pair).
3. For each hunk, look up overlapping symbols in the existing
   in-memory graph view (``impact_analyzer._GraphView``).
4. Union the seed list, run the same reverse-edge BFS as the
   regular ``/impact`` endpoint, and translate the result into the
   PR-impact response shape.
5. Optionally ask an LLM to write a one-paragraph review summary
   over the changed-symbol set + the impacted-symbol set. Failures
   here are non-fatal; the structured result is the source of truth.

Why this lives in its own module:
* Keeps the diff-parsing surface small and unit-testable separately
  from the BFS / vector-search code paths.
* Lets the router stay a thin façade over a single coroutine.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from pydantic import BaseModel

from app.config import settings
from app.dependencies import CODEGRAPH_LOCK, get_service_account_user
from app.models.requests import PrImpactRequest
from app.models.responses import (
    ChangedFile,
    ChangedSymbol,
    ImpactedFile,
    Subgraph,
    SubgraphEdge,
    SubgraphNode,
)
from app.services import impact_analyzer

logger = logging.getLogger(__name__)


# ── Dataclasses ────────────────────────────────────────────────────


@dataclass
class ChangedHunk:
    """One contiguous range of changed lines on the head side."""

    file_path: str
    new_start_line: int
    new_end_line: int  # inclusive
    change_type: str = "modified"  # added / modified / deleted / renamed


@dataclass
class PrImpactArtifacts:
    """Everything :func:`analyze_pr_impact` returns to the router."""

    diff_source: str
    base_ref: str | None
    head_ref: str | None
    changed_files: List[ChangedFile] = field(default_factory=list)
    seeds: List[SubgraphNode] = field(default_factory=list)
    impacted_files: List[ImpactedFile] = field(default_factory=list)
    subgraph: Subgraph = field(
        default_factory=lambda: Subgraph(nodes=[], edges=[])
    )
    summary: str = ""


# ── Public entrypoint ──────────────────────────────────────────────


async def analyze_pr_impact(req: PrImpactRequest) -> PrImpactArtifacts:
    """Resolve a diff, map to seeds, run BFS, return artifacts."""
    diff_text, diff_source = _resolve_diff_text(req)
    if not diff_text.strip():
        return PrImpactArtifacts(
            diff_source=diff_source,
            base_ref=req.base_ref,
            head_ref=req.head_ref,
        )

    parsed_files = parse_unified_diff(diff_text)
    if not parsed_files:
        return PrImpactArtifacts(
            diff_source=diff_source,
            base_ref=req.base_ref,
            head_ref=req.head_ref,
        )

    graph_view = await impact_analyzer.load_graph_view(req.dataset_name)

    seeds: list[str] = []
    seeds_set: set[str] = set()
    changed_files: list[ChangedFile] = []

    for file_path, hunks, change_type in parsed_files:
        file_seeds: list[str] = []
        # Collect every (line, line) overlap.
        for hunk in hunks:
            overlap = graph_view.find_symbols_in_range(
                file_path, hunk.new_start_line, hunk.new_end_line
            )
            for node_id in overlap:
                if node_id not in seeds_set:
                    seeds.append(node_id)
                    seeds_set.add(node_id)
                if node_id not in file_seeds:
                    file_seeds.append(node_id)

        # Per-file changed-symbol breakdown.
        change_lines_by_node = _change_lines_by_node(
            graph_view, file_path, hunks
        )
        changed_symbols: list[ChangedSymbol] = []
        for node_id in file_seeds:
            props = graph_view.nodes.get(node_id) or {}
            start, end = impact_analyzer._node_line_range(props)
            changed_symbols.append(
                ChangedSymbol(
                    node_id=node_id,
                    name=str(props.get("name") or node_id),
                    type=str(props.get("type") or "Unknown"),
                    file_path=file_path,
                    start_line=int(start or 0),
                    end_line=int(end or 0),
                    change_lines=sorted(change_lines_by_node.get(node_id, [])),
                )
            )
        # Optionally prune TestSymbol from the breakdown.
        if not req.include_tests:
            changed_symbols = [
                s for s in changed_symbols if s.type != "TestSymbol"
            ]

        total_changed = sum(
            (h.new_end_line - h.new_start_line + 1) for h in hunks
        )
        changed_files.append(
            ChangedFile(
                file_path=file_path,
                language=_guess_language(file_path),
                change_type=change_type,
                changed_line_count=total_changed,
                changed_symbols=changed_symbols,
            )
        )

    if not seeds:
        # Fall back: include every symbol in any changed file. Better
        # to over-report than to silently return nothing — the user
        # explicitly asked "what does this PR touch?".
        for file_path, _, _ in parsed_files:
            for node_id in graph_view.find_by_file(file_path):
                if node_id not in seeds_set:
                    seeds.append(node_id)
                    seeds_set.add(node_id)
        if not seeds:
            return PrImpactArtifacts(
                diff_source=diff_source,
                base_ref=req.base_ref,
                head_ref=req.head_ref,
                changed_files=changed_files,
            )

    # Run BFS reusing the existing helper.
    result = impact_analyzer.bfs_reverse(
        seeds=seeds[: req.max_nodes],
        depth=req.depth,
        max_nodes=req.max_nodes,
        graph_view=graph_view,
    )

    # Optional pruning of test nodes in the union subgraph.
    if not req.include_tests:
        kept_nodes = [n for n in result.nodes if n.type != "TestSymbol"]
        kept_ids = {n.id for n in kept_nodes}
        kept_edges = [
            e
            for e in result.edges
            if e.source in kept_ids and e.target in kept_ids
        ]
        result.nodes = kept_nodes
        result.edges = kept_edges
        result.impacted_files = [
            f
            for f in result.impacted_files
            if any(
                n.file_path == f.file_path and n.type != "TestSymbol"
                for n in result.nodes
            )
        ]

    summary = await _maybe_llm_summary(
        changed_files=changed_files,
        impacted_subgraph=result,
    )

    return PrImpactArtifacts(
        diff_source=diff_source,
        base_ref=req.base_ref,
        head_ref=req.head_ref,
        changed_files=changed_files,
        seeds=[graph_view.to_subgraph_node(s, "seed", 0) for s in seeds if graph_view.nodes.get(s)],
        impacted_files=list(result.impacted_files),
        subgraph=Subgraph(nodes=list(result.nodes), edges=list(result.edges)),
        summary=summary,
    )


# ── Diff source resolution ────────────────────────────────────────


def _resolve_diff_text(req: PrImpactRequest) -> tuple[str, str]:
    """Return ``(diff_text, source_label)`` based on the request shape."""
    if req.unified_diff and req.unified_diff.strip():
        return req.unified_diff, "unified_diff"

    if req.local_path:
        if not req.base_ref or not req.head_ref:
            raise ValueError(
                "local_path mode requires base_ref AND head_ref."
            )
        return _git_diff_local(req.local_path, req.base_ref, req.head_ref), "local_git"

    if req.github_url:
        if not req.base_ref or not req.head_ref:
            raise ValueError(
                "github_url mode requires base_ref AND head_ref."
            )
        token = (
            req.github_token.get_secret_value() if req.github_token else None
        )
        return _git_diff_clone(
            req.github_url, req.base_ref, req.head_ref, token
        ), "cloned"

    raise ValueError(
        "PrImpactRequest needs one of: unified_diff, "
        "(local_path + base_ref + head_ref), or "
        "(github_url + base_ref + head_ref)."
    )


def _git_diff_local(
    local_path: str, base_ref: str, head_ref: str
) -> str:
    """``git diff base..head -U0`` inside an existing local checkout."""
    try:
        from git import Repo  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "GitPython missing — pip install GitPython in the cognee venv."
        ) from exc
    root = Path(local_path).resolve()
    if not (root / ".git").exists():
        raise ValueError(
            f"local_path {local_path!r} is not a git working tree "
            f"(no .git directory)."
        )
    repo = Repo(str(root))
    # ``-U0`` keeps the @@ markers crisp (line numbers without
    # leading context lines so the parser doesn't have to subtract).
    return repo.git.diff(f"{base_ref}..{head_ref}", "-U0")


def _git_diff_clone(
    github_url: str,
    base_ref: str,
    head_ref: str,
    github_token: str | None = None,
) -> str:
    """Shallow clone enough history to diff the two refs.

    ``github_token`` is the per-call PAT; ``settings.github_token`` is
    the fallback. The token is stamped into the URL only for the
    clone call and scrubbed from any exception we re-raise.
    """
    try:
        from git import Repo  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            "GitPython missing — pip install GitPython in the cognee venv."
        ) from exc

    clone_root = settings.clone_root or tempfile.gettempdir()
    Path(clone_root).mkdir(parents=True, exist_ok=True)
    target = Path(clone_root) / (
        f"codegraph-pr-{os.getpid()}-"
        f"{_safe_url_tail(github_url)}-"
        f"{_safe_ref(base_ref)}-"
        f"{_safe_ref(head_ref)}"
    )
    if target.exists():
        shutil.rmtree(target, ignore_errors=True)

    effective_token = github_token or settings.github_token
    auth_url = _inject_token(github_url, effective_token)
    logger.info(
        "[PR] Cloning %s base=%s head=%s auth=%s -> %s",
        github_url,
        base_ref,
        head_ref,
        "per-call-token" if github_token else (
            "env-token" if settings.github_token else "anonymous"
        ),
        target,
    )
    # Full clone (no shallow) because shallow clones can't always
    # see both refs. PRs are small — the network hit is acceptable
    # for the POC.
    try:
        Repo.clone_from(auth_url, str(target))
    except Exception as exc:  # noqa: BLE001
        safe = str(exc).replace(auth_url, github_url)
        # Reuse the ingest-side classifier so the operator sees the
        # same actionable hint regardless of which endpoint failed.
        from app.services.repo_loader import _looks_like_auth_failure

        if _looks_like_auth_failure(safe):
            hint = (
                "Authentication failed. Paste a GitHub PAT into the "
                "'GitHub PAT' field of the PR impact panel (visible "
                "in the 'Clone GitHub' mode) or set "
                "COGNEE_CODEGRAPH_GITHUB_TOKEN. If a PAT is already "
                "set but still failing, check ALL of: "
                "(1) scope -- `repo` (classic) or fine-grained "
                "`Contents: read` on this repo, not expired; "
                "(2) SSO authorisation -- for Accenture and most "
                "enterprise GitHubs, open the PAT settings page and "
                "click 'Configure SSO' -> 'Authorize' for the target "
                "org, otherwise the token is rejected with the exact "
                "same 'Invalid username or token' message; "
                "(3) restart the service if you just updated the "
                "code -- the old URL-injection logic stays loaded "
                "until the process restarts."
            )
            raise RuntimeError(
                f"git clone failed for {github_url}: {hint} "
                f"-- git stderr: {safe}"
            ) from None
        raise RuntimeError(
            f"git clone failed for {github_url}: {safe}"
        ) from None

    try:
        repo = Repo(str(target))
        # Fetch both refs explicitly — some PRs reference SHAs not on
        # the default branch.
        try:
            repo.git.fetch("origin", base_ref, head_ref)
        except Exception:  # noqa: BLE001
            # Best-effort; the diff below will still fail clearly
            # if the ref is genuinely absent.
            logger.warning(
                "[PR] explicit fetch of %s / %s failed; relying on the clone",
                base_ref,
                head_ref,
            )
        return repo.git.diff(f"{base_ref}..{head_ref}", "-U0")
    finally:
        shutil.rmtree(target, ignore_errors=True)


def _inject_token(url: str, token: str | None) -> str:
    """Stamp a PAT into the URL using the universal placeholder form.

    Mirrors ``repo_loader._inject_github_token``. We use
    ``https://x-access-token:<TOKEN>@github.com/...`` rather than the
    bare ``https://<TOKEN>@github.com/...`` form because the latter
    is silently rejected with ``Invalid username or token`` against
    fine-grained PATs and most SSO-enforced enterprise orgs (Accenture
    being a common example). The placeholder is the only format
    GitHub guarantees across classic / fine-grained / GitHub App
    tokens.
    """
    if not token or "@github.com" in url:
        return url
    return url.replace("https://", f"https://x-access-token:{token}@", 1)


def _safe_url_tail(url: str) -> str:
    return (
        url.rstrip("/")
        .split("github.com/")[-1]
        .replace("/", "-")
        .replace(":", "-")
        .replace(".git", "")
    )[:60]


def _safe_ref(ref: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]", "_", ref)[:40]


# ── Unified-diff parser ────────────────────────────────────────────


_DIFF_HEADER_RE = re.compile(r"^diff --git a/(.+?) b/(.+)$")
_NEW_FILE_RE = re.compile(r"^new file mode")
_DELETED_FILE_RE = re.compile(r"^deleted file mode")
_RENAMED_RE = re.compile(r"^rename to (.+)$")
_PLUS_FILE_RE = re.compile(r"^\+\+\+ (?:b/)?(.+?)\s*$")
_HUNK_HEADER_RE = re.compile(
    r"^@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@"
)


def parse_unified_diff(
    text: str,
) -> List[tuple[str, List[ChangedHunk], str]]:
    """Parse a unified diff into ``(file_path, hunks, change_type)``.

    The parser is intentionally tolerant — it doesn't enforce the
    classical four-line file header. It needs ONE of the following
    per file:

    * ``diff --git a/... b/...`` header (preferred — gives both the
      old and new path).
    * A bare ``+++ b/<path>`` line (sometimes seen in PR review
      bots that omit the diff header).

    Hunks are recognised by their ``@@ -X,Y +A,B @@`` header — only
    the new-side line range is used (we don't need the old side for
    seed lookup).
    """
    files: list[tuple[str, list[ChangedHunk], str]] = []
    current_file: str | None = None
    current_change: str = "modified"
    current_hunks: list[ChangedHunk] = []

    for raw_line in text.splitlines():
        if raw_line.startswith("diff --git"):
            _flush_current(
                files, current_file, current_hunks, current_change
            )
            m = _DIFF_HEADER_RE.match(raw_line)
            if m is not None:
                current_file = m.group(2)
            else:
                current_file = None
            current_change = "modified"
            current_hunks = []
            continue
        if raw_line.startswith("new file mode"):
            current_change = "added"
            continue
        if raw_line.startswith("deleted file mode"):
            current_change = "deleted"
            continue
        if raw_line.startswith("rename to "):
            m = _RENAMED_RE.match(raw_line)
            if m is not None:
                current_file = m.group(1).strip()
                current_change = "renamed"
            continue
        if raw_line.startswith("+++ "):
            m = _PLUS_FILE_RE.match(raw_line)
            if m is not None:
                # Handle /dev/null (file deletion).
                value = m.group(1).strip()
                if value == "/dev/null":
                    current_change = "deleted"
                else:
                    current_file = value
            continue
        if raw_line.startswith("@@"):
            if current_file is None:
                continue
            m = _HUNK_HEADER_RE.match(raw_line)
            if m is None:
                continue
            start = int(m.group("start"))
            count = int(m.group("count") or "1")
            if count <= 0:
                # Pure deletion — the new side spans zero lines; we
                # still anchor on the surrounding line so the
                # symbol-overlap lookup can pick up callers.
                end = start
            else:
                end = start + count - 1
            current_hunks.append(
                ChangedHunk(
                    file_path=current_file,
                    new_start_line=start,
                    new_end_line=end,
                    change_type=current_change,
                )
            )
            continue

    _flush_current(files, current_file, current_hunks, current_change)
    return files


def _flush_current(
    files: list[tuple[str, list[ChangedHunk], str]],
    current_file: str | None,
    current_hunks: list[ChangedHunk],
    current_change: str,
) -> None:
    if current_file is None or not current_hunks:
        return
    files.append((current_file, list(current_hunks), current_change))


def _change_lines_by_node(
    graph_view,
    file_path: str,
    hunks: list[ChangedHunk],
) -> dict[str, list[int]]:
    """Return ``{node_id: [changed line numbers]}`` for one file.

    Bound to a single file so the cost stays O(symbols_in_file * hunks).
    """
    result: dict[str, list[int]] = {}
    symbols = graph_view.symbols_by_file.get(file_path, [])
    for node_id in symbols:
        props = graph_view.nodes.get(node_id) or {}
        start, end = impact_analyzer._node_line_range(props)
        if start is None or end is None:
            continue
        node_lines: list[int] = []
        for hunk in hunks:
            lo = max(start, hunk.new_start_line)
            hi = min(end, hunk.new_end_line)
            if lo <= hi:
                node_lines.extend(range(lo, hi + 1))
        if node_lines:
            result[node_id] = node_lines
    return result


def _guess_language(file_path: str) -> str | None:
    """Quick extension-to-language hint for the response.

    Doesn't need to be exhaustive — only the languages the ingest
    side actually parses matter.
    """
    lower = file_path.lower()
    if lower.endswith(".py"):
        return "python"
    if lower.endswith((".js", ".jsx")):
        return "javascript"
    if lower.endswith((".ts", ".tsx")):
        return "typescript"
    if lower.endswith(".java"):
        return "java"
    return None


# ── Optional LLM review summary ────────────────────────────────────


class _PrReviewSummary(BaseModel):
    """One-paragraph risk summary for a PR.

    Lives at module level (not nested in the function) so cognee's
    structured-output helper can serialise the schema; kept
    private (underscore prefix) because nothing outside this module
    needs it.
    """

    summary: str


async def _maybe_llm_summary(
    *,
    changed_files: list[ChangedFile],
    impacted_subgraph: impact_analyzer.ImpactResult,
) -> str:
    """Ask an LLM for a one-paragraph review summary.

    We don't gate the response on this — empty string just means
    "the LLM call failed or no LLM is configured". The structured
    seeds / impacted_files / subgraph are the authoritative output.
    """
    if not changed_files:
        return ""
    try:
        from cognee.infrastructure.llm.LLMGateway import LLMGateway
    except ImportError as exc:
        logger.info("[PR] LLM summary skipped: %s", exc)
        return ""

    # Compose a compact prompt — bullet form to keep token budget
    # predictable on big PRs.
    lines: list[str] = [
        "You are reviewing a pull request for risk. Provide ONE paragraph "
        "(<=120 words) summarising what changed and what's at risk. Stay "
        "factual; cite file paths from the lists. Do not invent symbols.",
        "",
        "## Changed files (with symbols)",
    ]
    for cf in changed_files[:30]:
        lines.append(
            f"- {cf.file_path} [{cf.change_type}, "
            f"{cf.changed_line_count} lines]"
        )
        for sym in cf.changed_symbols[:10]:
            lines.append(
                f"    * {sym.type} `{sym.name}` "
                f"(lines {sym.start_line}-{sym.end_line})"
            )

    lines.append("")
    lines.append("## Impacted (non-changed) symbols")
    other_nodes = [n for n in impacted_subgraph.nodes if n.role != "seed"]
    for node in other_nodes[:40]:
        lines.append(
            f"- {node.type} {node.name} ({node.file_path or '<unknown>'}) "
            f"distance={node.distance}"
        )

    prompt = "\n".join(lines)

    try:
        async with CODEGRAPH_LOCK:
            await get_service_account_user()  # ensure SDK is booted
            response = await LLMGateway.acreate_structured_output(
                text_input=prompt,
                system_prompt=(
                    "You write concise, factual code review summaries."
                ),
                response_model=_PrReviewSummary,
            )
    except Exception as exc:  # noqa: BLE001
        logger.info("[PR] LLM summary failed: %s", exc)
        return ""

    return getattr(response, "summary", "") or ""
