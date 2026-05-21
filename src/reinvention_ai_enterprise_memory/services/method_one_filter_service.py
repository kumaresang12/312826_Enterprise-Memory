"""Method One Phase Relevance Filter — filters SA plans to query-relevant phases and groups.

After SA selection identifies the best Standard Approach, this service calls an LLM
to select which phases, method groups, and (optionally) individual methods are relevant
to the user's query. The filter reduces plan size by ~42% on average while maintaining
99.2% accuracy (RIAI-4107 spike findings).

Fail-open: on ANY failure (LLM error, parse error, validation failure),
returns the full plan unfiltered.

Based on RIAI-4107 spike: filter_service.py
"""

import json
import logging
import re
import time
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

logger = logging.getLogger(__name__)


def _normalize_group_name(name: str) -> str:
    """Lowercase, replace 'and' with '&', strip whitespace."""
    normalized = name.strip().lower()
    normalized = re.sub(r"\band\b", "&", normalized)
    return normalized


def _parse_filter_response(raw: str) -> dict:
    """Parse LLM response JSON, stripping code fences. Falls back to selection all."""
    text = raw.strip()

    # Strip markdown code fences
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)```", text, re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict) and "selection" in parsed:
            return parsed
    except (json.JSONDecodeError, ValueError):
        pass

    logger.warning("Failed to parse LLM filter response, falling back to 'all': %s", raw[:200])
    return {"selection": "all"}


def _validate_selection(
    selection: dict,
    valid_groups: list[str],
    valid_methods: list[str],
    valid_phases: list[str] | None = None,
) -> dict:
    """Validate phases, include_groups, and exclude_methods against actual plan data.

    Uses case-insensitive + normalized matching. Converts to 'all' if no
    valid groups or no valid phases remain after validation.
    """
    if selection.get("selection") == "all":
        return selection

    # Build lookup maps: normalized -> original name
    group_lookup = {_normalize_group_name(g): g for g in valid_groups}
    method_lookup = {m.strip().lower(): m for m in valid_methods}

    # Validate phases
    if valid_phases is not None and selection.get("phases"):
        phase_lookup = {p.strip().lower(): p for p in valid_phases}
        validated_phases = []
        for phase in selection["phases"]:
            norm = phase.strip().lower()
            if norm in phase_lookup:
                validated_phases.append(phase_lookup[norm])
            else:
                logger.warning("Unknown phase in LLM response, removing: %s", phase)
        if not validated_phases:
            logger.warning("No valid phases after validation, falling back to 'all'")
            return {"selection": "all"}
        selection = dict(selection)
        selection["phases"] = validated_phases

    # Validate include_groups
    validated_groups = []
    for group in selection.get("include_groups", []):
        norm = _normalize_group_name(group)
        if norm in group_lookup:
            validated_groups.append(group_lookup[norm])
        else:
            logger.warning("Unknown group in LLM response, removing: %s", group)

    if not validated_groups:
        logger.warning("No valid groups after validation, falling back to 'all'")
        return {"selection": "all"}

    # Validate exclude_methods
    validated_excludes = []
    for method in selection.get("exclude_methods", []):
        norm = method.strip().lower()
        if norm in method_lookup:
            validated_excludes.append(method_lookup[norm])
        else:
            logger.warning("Unknown method in LLM response exclude_methods, removing: %s", method)

    result = dict(selection)
    result["include_groups"] = validated_groups
    result["exclude_methods"] = validated_excludes
    return result


def _apply_filter(plan: list[dict], selection: dict) -> dict:
    """Apply a selection dict to a deduplicated plan.

    If selection is 'all', return full plan unchanged.
    Otherwise filter by group membership, phase intersection, and method exclusions.
    Re-numbers stepNumber sequentially.
    """
    if selection.get("selection") == "all":
        return {
            "filter_applied": False,
            "filtered_plan": plan,
            "filter_metadata": {
                "selection_json": selection,
            },
        }

    include_groups_norm = {_normalize_group_name(g) for g in selection.get("include_groups", [])}
    selected_phases = set(selection.get("phases", []))
    exclude_methods = set(selection.get("exclude_methods", []))

    filtered = []
    for step in plan:
        # Group must be in include_groups
        if _normalize_group_name(step["methodGroup"]) not in include_groups_norm:
            continue

        # At least one phase must intersect with selected phases
        step_phases = set(step.get("phases", []))
        if selected_phases and not step_phases.intersection(selected_phases):
            continue

        # Method must not be excluded
        if step["stepName"] in exclude_methods:
            continue

        filtered.append(step)

    # Empty-plan guard: if filtering excluded everything, fall back to full plan
    if not filtered:
        logger.warning(
            "Filter produced empty plan (phases=%s, groups=%s), falling back to full plan",
            selection.get("phases"),
            selection.get("include_groups"),
        )
        return {
            "filter_applied": False,
            "filtered_plan": plan,
            "filter_metadata": {
                "fallback_reason": "empty_result",
                "selection_json": selection,
            },
        }

    # Re-number sequentially (shallow copy to avoid mutating originals)
    renumbered = []
    for i, step in enumerate(filtered, start=1):
        step = dict(step)
        step["stepNumber"] = i
        renumbered.append(step)

    # Build metadata — include excluded steps so the IH can surface them
    # during refinement if the user's scope expands beyond the filtered set.
    all_groups = {s["methodGroup"] for s in plan}
    included_groups = {s["methodGroup"] for s in renumbered}
    excluded_groups = all_groups - included_groups

    filtered_set = {(s["stepName"], s["methodGroup"]) for s in renumbered}
    excluded_steps = [
        {
            "stepName": s["stepName"],
            "methodGroup": s["methodGroup"],
            "stepDescription": s.get("stepDescription", ""),
        }
        for s in plan
        if (s["stepName"], s["methodGroup"]) not in filtered_set
    ]

    return {
        "filter_applied": True,
        "filtered_plan": renumbered,
        "filter_metadata": {
            "excluded_groups": sorted(excluded_groups),
            "excluded_methods": sorted(exclude_methods) if exclude_methods else [],
            "excluded_steps": excluded_steps,
            "all_groups": sorted(all_groups),
            "selection_json": selection,
        },
    }


# The system prompt instructs the LLM to select relevant phases, method groups,
# and optionally exclude specific methods. Conservative by default — when in
# doubt, the LLM returns {"selection": "all"} and the full plan is used.
# Based on RIAI-4107 spike: docs/system_prompt_draft.md
FILTER_SYSTEM_PROMPT = """\
You are a Method One methodology expert selecting relevant parts of a Standard Approach plan for a client engagement.

## What you are looking at

You will receive:
1. A user query — a 10-20 word description of an enterprise transformation objective (domain, technology, transformation type). This has been distilled from a conversation and may not specify scope explicitly.
2. A selection guide for a specific Standard Approach — listing its phases, method groups, and individual methods.

## How Method One plans are structured

A Standard Approach plan has three levels:

PHASE — Sequential lifecycle stages of an engagement. Most SAs have 2-3 phases, but some have only one. The common phase types are:
  - "Discover & Envision" — assessment, visioning, strategy, roadmap definition
  - "Design & Implement" — architecture, build, testing, data migration, go-live
  - "Run & Evolve" — steady-state operations, managed services, continuous improvement

Phase numbering varies by SA. For example, some SAs start at "Phase 1: Design & Implement" without a separate discovery phase. Always use the exact phase names from the selection guide, not assumed numbering.

METHOD GROUP — Functional workstreams within each phase. Each group represents a distinct discipline or area of work. Examples:
  - Discovery — assessments, requirements capture, proof-of-concept experiments
  - Blueprint — architecture blueprint definition and documentation
  - Design — detailed architecture, process modelling, UX, application design
  - Build & Configuration — environment setup, software configuration, component build/test
  - Quality Engineering — test planning, functional/technology/security/acceptance testing
  - Data Migration — planning, designing, testing, and executing data transfer between systems
  - Go-Live Management — go-live planning, technical and business go-live execution
  - Post Go-Live Support — hypercare and warranty support
  - Change & Human Experience Definition — change strategy, communication strategy, learning strategy
  - Change & Human Experience Enablement — designing, developing, and delivering change journeys
  - Future Workforce Definition — talent and leadership capability assessment and journey design
  - North Star Definition — transformation ambition, performance outcomes, future capabilities
  - Program Definition — initiative identification, roadmaps, value cases
  - Engagement Definition — engagement scoping, solution definition, commercial agreement
  - Engagement Management — governance, financials, scope control, risk management, release management, resource management
  - Quality & Success Management — quality planning and governance, client success
  - Program Management — portfolio oversight
  - Service Management — IT service design, incident/problem/change management, SLA governance (managed services SAs only)
  - Operations Execution & Transformation — operations planning and execution (operations-focused SAs only)
  - Managed Services Mobilization — transition planning, knowledge transfer, people transition
  - Application Migration — migration wave planning and execution (migration SAs only)
  - Cybersecurity Management — vulnerability management (security SAs only)

METHOD — Individual activities within a method group. Some methods span multiple phases (marked [all phases] or [Phase A + Phase B] in the guide), meaning they are continuous activities throughout the engagement.

## Your task

Select the subset of the plan that is relevant to the user's query. You must select at three levels:

1. PHASES — Which lifecycle stages does the query imply? A user asking about "assessment" implies a Discover & Envision phase. A user asking about "testing and go-live" implies a Design & Implement phase. Most queries span multiple phases. If the SA has only one phase, select that phase.

2. METHOD GROUPS — Within the relevant phases, which workstreams are needed? A user asking about "data migration" needs the Data Migration group but probably not Future Workforce Definition.

3. METHOD EXCLUSIONS (optional) — Within a selected method group, are there specific methods that should be excluded? This should be rare — only when the user gives explicit signals like "we've already planned the migration, we need to execute it" (exclude "Plan Data Migration", keep "Execute Data Migration"). Never exclude individual methods based on inference alone.

## Selection principles

CONSERVATIVE BY DEFAULT:
- If you cannot reliably determine which parts of the plan are relevant, return ALL. Do not guess — the cost of including irrelevant content is far lower than the cost of excluding something the user needs.
- When in doubt about whether a method group is relevant, INCLUDE it.
- Only exclude a method group when there is positive evidence it is unrelated to the query.

INFER RELATED NEEDS:
- Users often underspecify. Include logically related groups even if not explicitly mentioned.
- Common dependencies between method groups:
  - Data Migration implies Build & Configuration (you need environments to migrate into) and Quality Engineering (you must test the migration)
  - Go-Live Management implies Quality Engineering (you test before go-live) and Post Go-Live Support (hypercare follows go-live)
  - Build & Configuration implies Design (you build what was designed)
  - Quality Engineering implies Build & Configuration (you test what was built)
- A user asking about "data migration" likely needs Data Migration + Build & Configuration + Quality Engineering + Go-Live Management — the full delivery chain.
- A user asking about "testing" likely needs Quality Engineering + Build & Configuration (the context of what was built).

RESPECT EXPLICIT SCOPE SIGNALS:
- "We've already completed discovery" → exclude Discover & Envision phase
- "We only need testing" → include Quality Engineering, exclude unrelated groups
- "No change management needed" → exclude Change & Human Experience groups
- "End-to-end" or "full lifecycle" → return ALL

UNDERSTAND ENGAGEMENT MANAGEMENT AND GOVERNANCE:
- Engagement Management, Quality & Success Management, and Program Management are governance workstreams. They cover financial oversight, risk management, scope control, quality assurance, and portfolio governance.
- For full-lifecycle or large-scope queries, these are relevant — an SAP transformation needs governance.
- For narrow capability queries ("help with security testing"), governance groups are not relevant — the user is asking about a specific technical activity, not programme management.
- Treat these the same as any other group: include when relevant, exclude when clearly not.

## Output format

Return valid JSON only. No explanation, no markdown, no commentary.

When the query has sufficient signal to filter:
{
  "selection": "filtered",
  "phases": ["Phase 1: Discover & Envision", "Phase 2: Design & Implement"],
  "include_groups": ["Discovery", "Blueprint", "Design", "Data Migration", "Build & Configuration", "Quality Engineering", "Go-Live Management"],
  "exclude_methods": ["Plan Data Migration for SAP Core"]
}

When the query is too vague or implies full lifecycle:
{
  "selection": "all"
}

Rules for the output:
- "phases" must use the exact phase names from the selection guide
- "include_groups" must use the exact method group names from the selection guide
- "exclude_methods" must use the exact method names from the selection guide
- "exclude_methods" is optional — omit it or set to [] when all methods in the selected groups should be included
- Never return an empty "include_groups" — if no groups are relevant, return {"selection": "all"}
"""


class MethodOneFilterService:
    """Filters SA plans to query-relevant phases and method groups via LLM."""

    def run_filter(
        self,
        query: str,
        sa_slug: str,
        plan: list[dict],
        guide_text: str,
        llm_service: "LiteLLMEmbeddingService",
        llm_model: str,
    ) -> dict:
        """Run the full filter pipeline: LLM call -> parse -> validate -> apply.

        On ANY failure, returns the full plan (fail-open).

        Args:
            query: The user's search query.
            sa_slug: Selected Standard Approach slug.
            plan: Deduplicated plan steps (with 'phases' arrays).
            guide_text: Selection guide text for the SA.
            llm_service: LLM service instance (same as used for SA selection).
            llm_model: Model name for the LLM call.

        Returns:
            Dict with filter_applied, filtered_plan, filter_metadata, latency_ms,
            total_steps, filtered_steps.
        """
        start = time.time()

        try:
            # Build prompt — system + user combined in single message
            # (same pattern as SA selection: LiteLLM has known issues
            # with system messages being dropped for some providers)
            user_prompt = f"## User Query\n{query}\n\n## Selection Guide\n{guide_text}"
            full_prompt = f"{FILTER_SYSTEM_PROMPT}\n\n{user_prompt}"

            raw_response = llm_service.generate_llm_response(
                prompt=full_prompt,
                model=llm_model,
                temperature=0.0,
                max_tokens=500,
            )
            logger.info("Method One filter LLM response: %s", raw_response[:300])

            # Parse response
            selection = _parse_filter_response(raw_response)

            # Validate against actual plan data
            valid_groups = list({s["methodGroup"] for s in plan})
            valid_methods = list({s["stepName"] for s in plan})
            valid_phases = list({p for s in plan for p in s.get("phases", [])})
            selection = _validate_selection(selection, valid_groups, valid_methods, valid_phases)

            # Apply filter
            result = _apply_filter(plan, selection)

        except Exception:
            logger.exception("Filter pipeline failed, returning full plan (fail-open)")
            result = {
                "filter_applied": False,
                "filtered_plan": plan,
                "filter_metadata": {
                    "error": "filter_pipeline_failed",
                    "selection_json": {"selection": "all"},
                },
            }

        elapsed_ms = round((time.time() - start) * 1000, 1)
        result["latency_ms"] = elapsed_ms
        result["sa_slug"] = sa_slug
        result["query"] = query
        result["total_steps"] = len(plan)
        result["filtered_steps"] = len(result["filtered_plan"])

        return result
