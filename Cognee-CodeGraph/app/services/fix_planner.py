"""Subgraph + intent -> structured fix plan.

The planner is intentionally thin around an LLM call:

1. Run :func:`analyze_impact` to get the seeds + reverse-traversal
   subgraph (the "evidence").
2. Build a compact prompt from the seed source + each impacted node's
   source preview. The subgraph is small (≤ ``max_nodes``) so the
   prompt usually fits well within the LLM's context window.
3. Ask the LLM to emit a :class:`FixPlan` (Pydantic) via cognee's
   ``LLMGateway.acreate_structured_output``. Cognee handles the
   structured-output framework selection (Instructor / BAML), retries,
   and JSON repair for us.
4. Post-process: for each ``FixStep``, look up the impacted node
   whose file matches the step's ``file`` and stamp the BFS path
   from that node back to a seed onto ``impact_edge_path``. That's
   the "evidence chain" the UI surfaces below the plan.

Failure modes
-------------
* No seeds resolved → return an empty plan with a clear summary so
  the UI can prompt the user to refine the target.
* LLM raises → fail-loud at the router layer with 502.
* Plan referencing a file not in the subgraph → still rendered, just
  without an ``impact_edge_path`` (UI shows "no traversal evidence
  for this step" in that case).
"""

from __future__ import annotations

import logging
from typing import List

from app.models.requests import FixPlanRequest
from app.models.responses import (
    FixPlan,
    FixStep,
    Subgraph,
    SubgraphEdge,
    SubgraphNode,
)
from app.services import impact_analyzer

logger = logging.getLogger(__name__)


# Hard cap on snippets we paste into the prompt. Bigger snippets mean
# the LLM has more context but also more chance to hallucinate
# unrelated edits. 240 chars (~6 lines) is enough for the LLM to see
# the symbol's signature + start of body.
_SNIPPET_CHARS = 600
# Hard cap on impacted nodes we include in the prompt body. Anything
# past this gets summarised as "(N more impacted files, see subgraph)".
_PROMPT_NODE_BUDGET = 25


# ── Public API ─────────────────────────────────────────────────────


async def build_fix_plan(req: FixPlanRequest) -> tuple[FixPlan, impact_analyzer.ImpactResult]:
    """Run impact analysis + ask the LLM for a plan.

    Returns ``(plan, impact_result)`` so the router can echo the
    subgraph + seeds + impacted files in the response body.
    """
    impact = await impact_analyzer.analyze_impact(
        dataset_name=req.dataset_name,
        target=req.target,
        depth=req.depth,
        max_nodes=req.max_nodes,
    )

    if not impact.seeds:
        return (
            FixPlan(
                summary=(
                    "No seed symbol could be resolved for this target. "
                    "Try refining the file/symbol or use a richer "
                    "free-text description that the CodeSummary "
                    "vector index can match."
                ),
                steps=[],
                risks=[],
                test_strategy="",
            ),
            impact,
        )

    plan = await _call_llm_for_plan(req, impact)
    plan = _stamp_edge_paths(plan, impact)
    return plan, impact


# ── Internals ──────────────────────────────────────────────────────


async def _call_llm_for_plan(
    req: FixPlanRequest,
    impact: impact_analyzer.ImpactResult,
) -> FixPlan:
    """Compose the prompt and call cognee's LLMGateway."""
    try:
        from cognee.infrastructure.llm.LLMGateway import LLMGateway
    except ImportError as exc:
        raise RuntimeError(
            "cognee SDK LLMGateway is not importable. Ensure the "
            "cognee venv is active. "
            f"Underlying error: {exc}"
        ) from exc

    system_prompt = _SYSTEM_PROMPT.strip()
    user_input = _build_user_input(req, impact)

    logger.info(
        "[FIX-PLAN] LLM call: seeds=%d impacted=%d prompt_chars=%d",
        len(impact.seeds),
        len(impact.nodes) - len(impact.seeds),
        len(user_input),
    )

    plan = await LLMGateway.acreate_structured_output(
        text_input=user_input,
        system_prompt=system_prompt,
        response_model=FixPlan,
    )
    if not isinstance(plan, FixPlan):
        # Some structured-output frameworks return dicts that
        # validate against the model. Normalise.
        plan = FixPlan.model_validate(plan)
    return plan


def _build_user_input(
    req: FixPlanRequest,
    impact: impact_analyzer.ImpactResult,
) -> str:
    """Assemble a compact prompt: intent + seeds + impacted snippets."""
    parts: List[str] = []
    parts.append("USER INTENT:")
    parts.append(req.intent.strip())
    parts.append("")

    parts.append("SEED SYMBOL(S) — the code the user wants to change:")
    for seed in impact.seeds:
        parts.append(_format_node_snippet(seed, label="SEED"))
    parts.append("")

    # Sort impacted nodes by distance ascending so the LLM sees the
    # closest dependencies first — they tend to need the loudest edits.
    impacted = [n for n in impact.nodes if n.role != "seed"]
    impacted.sort(key=lambda n: (n.distance, n.file_path or "", n.name))

    if impacted:
        parts.append("IMPACTED SYMBOLS — these depend on the seeds:")
        for sub_node in impacted[:_PROMPT_NODE_BUDGET]:
            parts.append(_format_node_snippet(sub_node, label="IMPACTED"))
        if len(impacted) > _PROMPT_NODE_BUDGET:
            parts.append(
                f"(… plus {len(impacted) - _PROMPT_NODE_BUDGET} more "
                "impacted nodes — see the rendered subgraph for full "
                "list.)"
            )
        parts.append("")

    parts.append(
        "Produce a fix plan with ordered steps. For every step, name "
        "the file it touches and (if applicable) the symbol inside "
        "that file. Steps must be concrete edits, not abstract "
        "recommendations. List the risks of the change and a brief "
        "testing strategy that exercises the impacted paths."
    )
    return "\n".join(parts)


def _format_node_snippet(node: SubgraphNode, label: str) -> str:
    location = f"{node.file_path or '<unknown>'}::{node.name}"
    snippet = (node.source_preview or "").strip()
    if len(snippet) > _SNIPPET_CHARS:
        snippet = snippet[:_SNIPPET_CHARS] + "…"
    head = f"[{label}] {location}  (type={node.type}, distance={node.distance})"
    if not snippet:
        return head
    return f"{head}\n```{node.language or ''}\n{snippet}\n```"


def _stamp_edge_paths(
    plan: FixPlan, impact: impact_analyzer.ImpactResult
) -> FixPlan:
    """Attach BFS edge paths to each step so the UI can render evidence.

    For every step in the plan we find the impact-subgraph node
    whose ``file_path`` matches the step's ``file``; if there are
    multiple (a file with several impacted symbols) we pick the one
    closest to a seed. The path of node IDs from that node back to
    a seed lives in ``impact.paths``.
    """
    # Pre-bucket nodes by file -> sorted by distance ascending.
    nodes_by_file: dict[str, List[SubgraphNode]] = {}
    for sub_node in impact.nodes:
        if not sub_node.file_path:
            continue
        nodes_by_file.setdefault(sub_node.file_path, []).append(sub_node)
    for bucket in nodes_by_file.values():
        bucket.sort(key=lambda n: n.distance)

    new_steps: List[FixStep] = []
    for step in plan.steps:
        candidates = nodes_by_file.get(step.file, [])
        edge_path: List[str] = []
        if candidates:
            # Prefer a node whose name matches the step's symbol when
            # the step specifies one — otherwise the closest impacted
            # node in that file.
            picked = None
            if step.symbol:
                picked = next(
                    (c for c in candidates if c.name == step.symbol),
                    None,
                )
            if picked is None:
                picked = candidates[0]
            edge_path = list(impact.paths.get(picked.id, []))
        new_steps.append(
            FixStep(
                file=step.file,
                symbol=step.symbol,
                edit_description=step.edit_description,
                rationale=step.rationale,
                impact_edge_path=edge_path,
            )
        )
    return FixPlan(
        summary=plan.summary,
        steps=new_steps,
        risks=plan.risks,
        test_strategy=plan.test_strategy,
    )


# ── Prompt ─────────────────────────────────────────────────────────


_SYSTEM_PROMPT = """
You are a Staff Software Engineer doing a code review. You are
given:

  * a USER INTENT — what the user wants to do or fix in the code,
  * one or more SEED SYMBOLS — the function(s) / class(es) the user
    is changing,
  * a list of IMPACTED SYMBOLS — every function / class that depends
    on the seeds (transitive callers, importers, subclasses) up to a
    fixed BFS depth.

Your job is to produce a step-by-step fix plan that addresses the
user intent AND every impacted symbol that needs follow-up edits to
stay consistent with the seed change.

Constraints:

  * Each FixStep must name a real ``file`` from the SEED or IMPACTED
    list above. Don't invent new files.
  * If a step targets a single symbol inside the file, set ``symbol``
    to the function/class name. If it's a file-level change (e.g.
    "update imports") leave ``symbol`` null.
  * ``edit_description`` must be a single, concrete edit the engineer
    can perform — not a generic recommendation. Reference the function
    or line by name.
  * ``rationale`` must explicitly state WHY this step is needed,
    referencing the dependency edge (e.g. "verify_password is called
    by login_route → after the signature change here, the call site
    must update args").
  * Steps should be ordered so dependencies are addressed first: edit
    the seed before its callers, edit a base class before its
    subclasses.
  * ``risks`` should be a short list of the most likely things to
    break with this change.
  * ``test_strategy`` should describe how the engineer can verify
    they haven't broken any impacted path — name the specific
    impacted files / symbols.

Output format must conform to the FixPlan schema you've been given.
"""
