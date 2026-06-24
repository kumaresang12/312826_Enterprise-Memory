"""Build a structured fix plan from impact-analysis evidence."""

from __future__ import annotations

import logging
from typing import List

from upstream_ext import impact_analyzer
from upstream_ext.code_search_models import FixPlan, FixPlanRequest, FixStep

logger = logging.getLogger(__name__)

_SNIPPET_CHARS = 600
_PROMPT_NODE_BUDGET = 25


async def build_fix_plan(
    req: FixPlanRequest,
    user: object,
) -> tuple[FixPlan, impact_analyzer.ImpactResult]:
    """Run impact analysis and produce a structured plan.

    Returns both plan and impact so the router can return seeds/subgraph data.
    """
    impact = await impact_analyzer.analyze_impact(
        dataset_name=req.dataset_name,
        target=(req.target or impact_analyzer.ImpactTarget()),
        depth=req.depth,
        max_nodes=req.max_nodes,
        user=user,
    )

    if not impact.seeds:
        return (
            FixPlan(
                summary=(
                    "No seed symbol could be resolved for this target. "
                    "Try refining file/symbol target or provide a richer description."
                ),
                steps=[],
                risks=[],
                test_strategy="",
            ),
            impact,
        )

    plan = await _build_plan(req, impact)
    plan = _stamp_edge_paths(plan, impact)
    return plan, impact


async def _build_plan(
    req: FixPlanRequest,
    impact: impact_analyzer.ImpactResult,
) -> FixPlan:
    """Prefer LLM structured output, with deterministic fallback."""
    try:
        from cognee.infrastructure.llm.LLMGateway import LLMGateway
    except Exception as exc:  # noqa: BLE001
        logger.warning("[FIX-PLAN] LLMGateway unavailable, using fallback plan: %s", exc)
        return _fallback_plan(req, impact)

    user_input = _build_user_input(req, impact)
    logger.info(
        "[FIX-PLAN] LLM call: seeds=%d impacted=%d prompt_chars=%d",
        len(impact.seeds),
        max(0, len(impact.nodes) - len(impact.seeds)),
        len(user_input),
    )

    try:
        plan = await LLMGateway.acreate_structured_output(
            text_input=user_input,
            system_prompt=_SYSTEM_PROMPT.strip(),
            response_model=FixPlan,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("[FIX-PLAN] LLM structured output failed, using fallback: %s", exc)
        return _fallback_plan(req, impact)

    if not isinstance(plan, FixPlan):
        try:
            plan = FixPlan.model_validate(plan)
        except Exception as exc:  # noqa: BLE001
            logger.warning("[FIX-PLAN] LLM plan validation failed, using fallback: %s", exc)
            return _fallback_plan(req, impact)

    if not plan.steps:
        return _fallback_plan(req, impact)
    return plan


def _build_user_input(
    req: FixPlanRequest,
    impact: impact_analyzer.ImpactResult,
) -> str:
    parts: List[str] = []
    parts.append("USER INTENT:")
    parts.append(req.intent.strip())
    parts.append("")

    parts.append("SEED SYMBOL(S):")
    for seed in impact.seeds:
        parts.append(_format_node_snippet(seed, label="SEED"))
    parts.append("")

    impacted = [n for n in impact.nodes if n.role != "seed"]
    impacted.sort(key=lambda n: (n.distance, n.file_path or "", n.name))

    if impacted:
        parts.append("IMPACTED SYMBOLS:")
        for sub_node in impacted[:_PROMPT_NODE_BUDGET]:
            parts.append(_format_node_snippet(sub_node, label="IMPACTED"))
        if len(impacted) > _PROMPT_NODE_BUDGET:
            parts.append(
                f"(... plus {len(impacted) - _PROMPT_NODE_BUDGET} more impacted nodes.)"
            )
        parts.append("")

    parts.append(
        "Produce a concrete ordered fix plan. Each step must include file, optional symbol, "
        "edit_description, and rationale. Include risks and a concise test strategy."
    )
    return "\n".join(parts)


def _format_node_snippet(node: object, label: str) -> str:
    location = f"{getattr(node, 'file_path', None) or '<unknown>'}::{getattr(node, 'name', '<unnamed>')}"
    node_type = str(getattr(node, "type", "Unknown"))
    distance = int(getattr(node, "distance", 0) or 0)
    snippet = str(getattr(node, "source_preview", "") or "").strip()
    if len(snippet) > _SNIPPET_CHARS:
        snippet = snippet[:_SNIPPET_CHARS] + "..."
    head = f"[{label}] {location} (type={node_type}, distance={distance})"
    if not snippet:
        return head
    lang = str(getattr(node, "language", "") or "")
    return f"{head}\n```{lang}\n{snippet}\n```"


def _fallback_plan(
    req: FixPlanRequest,
    impact: impact_analyzer.ImpactResult,
) -> FixPlan:
    impacted = [n for n in impact.nodes if n.role != "seed"]
    impacted.sort(key=lambda n: (n.distance, n.file_path or "", n.name))

    steps: list[FixStep] = []

    for seed in impact.seeds[:5]:
        steps.append(
            FixStep(
                file=seed.file_path or "<unknown>",
                symbol=seed.name,
                edit_description=(
                    "Implement the requested change for this seed symbol and update its signature/behavior "
                    "to match the intent."
                ),
                rationale=(
                    "This is a directly targeted seed symbol and should be updated before dependent callers."
                ),
                impact_edge_path=[],
            )
        )

    for node in impacted[:8]:
        steps.append(
            FixStep(
                file=node.file_path or "<unknown>",
                symbol=node.name,
                edit_description=(
                    "Update this dependent symbol to align with the seed changes (imports, call shape, and guards)."
                ),
                rationale=(
                    "Impact analysis identified this node as dependent on the changed seed symbol(s)."
                ),
                impact_edge_path=[],
            )
        )

    if not steps:
        steps.append(
            FixStep(
                file="<unknown>",
                symbol=None,
                edit_description="Review the seed implementation and update direct dependents.",
                rationale="Fallback plan generated because no impacted nodes were available.",
                impact_edge_path=[],
            )
        )

    return FixPlan(
        summary=(
            "Apply seed changes first, then update dependent callers/importers indicated by the impact graph."
        ),
        steps=steps,
        risks=[
            "Call signatures may diverge across impacted files.",
            "Behavioral regressions can surface in transitive callers.",
            "Missing null/edge-case handling after contract changes.",
        ],
        test_strategy=(
            "Run unit/integration tests for the edited files, then execute end-to-end scenarios for the changed "
            "seed behavior and its main call paths."
        ),
    )


def _stamp_edge_paths(
    plan: FixPlan,
    impact: impact_analyzer.ImpactResult,
) -> FixPlan:
    nodes_by_file: dict[str, list] = {}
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
            picked = None
            if step.symbol:
                picked = next((c for c in candidates if c.name == step.symbol), None)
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


_SYSTEM_PROMPT = """
You are a Staff Software Engineer planning safe code edits.
You are given a user intent plus seed and impacted symbols from a dependency graph.
Return a FixPlan with concrete, ordered edits.
Only reference files and symbols present in the provided context.
Prioritize seed edits first, then direct and transitive dependents.
"""
