"""Journey plan synthesis — deterministic grounded + LLM ungrounded paths.

Grounded: delegates to PlanBuilder (graph-driven structure + content-grounded descriptions).
Ungrounded: LLM invents its own plan (no Method One context) for comparison.
"""

import logging

import networkx as nx

from src.schema.models import (
    ComparisonResult,
    ExpansionResult,
    GovernanceMethod,
    JourneyPlan,
    PlanBuildResult,
    PlanPhase,
    PlanStep,
)
from src.services.content_store import ContentStore
from src.services.llm_service import complete_json
from src.services.plan_builder import PlanBuilder

logger = logging.getLogger(__name__)

_PLAN_JSON_SCHEMA = """{
  "plan_title": "string",
  "plan_summary": "string (2-3 sentences)",
  "phases": [
    {
      "phase_name": "string",
      "phase_description": "string (1-2 sentences)",
      "steps": [
        {
          "step_number": "int (sequential within phase)",
          "method_nid": "int (from 90001+)",
          "method_title": "string",
          "method_group": "string",
          "description": "string (1-2 sentences)",
          "key_deliverables": ["string"],
          "required_inputs": ["string"]
        }
      ]
    }
  ],
  "governance_methods": [
    {
      "method_nid": "int",
      "method_title": "string",
      "description": "string (1 sentence)",
      "applies_to_phases": ["string (phase names)"]
    }
  ]
}"""

_UNGROUNDED_SYSTEM_PROMPT = """You are a consultant creating a structured journey plan for a client engagement.

Create a realistic, detailed engagement plan with phases and steps. Use your knowledge of consulting methodology to structure the plan logically.

For each step, assign a unique method_nid (starting from 90001) and create descriptive titles and descriptions.

Return valid JSON matching the schema exactly."""


class SynthesisService:
    """Journey plan synthesis with deterministic grounded and LLM ungrounded paths."""

    def __init__(
        self,
        G: nx.MultiDiGraph,
        content_store: ContentStore,
    ) -> None:
        self._G = G
        self._content = content_store
        self._builder = PlanBuilder(G, content_store)

    def synthesize_grounded(
        self,
        expansion_result: ExpansionResult,
        query: str,
        sa_title: str | None = None,
        contextualize: bool = True,
    ) -> PlanBuildResult:
        """Build a deterministic grounded plan from expansion result.

        Delegates entirely to PlanBuilder.
        """
        result = self._builder.build(
            expansion_result, query, sa_title=sa_title, contextualize=contextualize
        )
        logger.info(
            "Grounded plan: %d phases, %d methods, %d governance, source=%s",
            len(result.plan.phases),
            result.plan.method_count,
            len(result.plan.governance_methods),
            result.description_source,
        )
        return result

    def synthesize_ungrounded(
        self,
        query: str,
        temperature: float = 0.0,
    ) -> JourneyPlan:
        """Synthesize an ungrounded journey plan (no Method One context)."""
        messages = [
            {"role": "system", "content": _UNGROUNDED_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": (
                    f"## Engagement\n{query}\n\n"
                    f"## Output Schema\n```json\n{_PLAN_JSON_SCHEMA}\n```\n\n"
                    "Create a comprehensive journey plan for this engagement. "
                    "Return the JSON plan."
                ),
            },
        ]

        raw = complete_json(
            messages=messages,
            temperature=temperature,
            max_tokens=16384,
        )

        plan = _parse_ungrounded_plan(raw)
        logger.info(
            "Ungrounded plan: %d phases, %d steps, %d governance",
            len(plan.phases),
            sum(len(p.steps) for p in plan.phases),
            len(plan.governance_methods),
        )
        return plan

    def run_comparison(
        self,
        expansion_result: ExpansionResult,
        query: str,
        sa_title: str | None = None,
        contextualize: bool = True,
    ) -> ComparisonResult:
        """Run grounded vs ungrounded comparison for a query."""
        logger.info("Running comparison for: %s", query[:80])

        # Grounded (deterministic)
        build_result = self.synthesize_grounded(
            expansion_result, query, sa_title=sa_title, contextualize=contextualize
        )

        # Ungrounded (LLM)
        ungrounded_plan = self.synthesize_ungrounded(query)

        # Compute comparison metrics
        grounded = build_result.plan
        grounded_step_count = sum(len(p.steps) for p in grounded.phases)
        ungrounded_step_count = sum(len(p.steps) for p in ungrounded_plan.phases)

        metrics = {
            "grounded_phases": len(grounded.phases),
            "grounded_steps": grounded_step_count,
            "grounded_governance": len(grounded.governance_methods),
            "grounded_method_count": grounded.method_count,
            "ungrounded_phases": len(ungrounded_plan.phases),
            "ungrounded_steps": ungrounded_step_count,
            "ungrounded_governance": len(ungrounded_plan.governance_methods),
            "grounded_completeness": build_result.validation.method_completeness,
            "grounded_groundedness": build_result.validation.groundedness_score,
            "grounded_ordering_violations": build_result.validation.ordering_violations,
            "grounded_cycle_count": build_result.validation.cycle_count,
            "grounded_description_source": build_result.description_source,
            "grounded_sa_alignment": build_result.validation.sa_alignment,
        }

        return ComparisonResult(
            query=query,
            grounded_plan=grounded,
            ungrounded_plan=ungrounded_plan,
            grounded_validation=build_result.validation,
            metrics=metrics,
        )


def _parse_ungrounded_plan(raw: dict) -> JourneyPlan:
    """Parse raw JSON into JourneyPlan for the ungrounded path."""
    phases = []
    for p in raw.get("phases", []):
        steps = []
        for s in p.get("steps", []):
            steps.append(
                PlanStep(
                    step_number=s.get("step_number", 0),
                    method_nid=s.get("method_nid", 0),
                    method_title=s.get("method_title", ""),
                    method_group=s.get("method_group", ""),
                    description=s.get("description", ""),
                    key_deliverables=s.get("key_deliverables", []),
                    required_inputs=s.get("required_inputs", []),
                )
            )
        phases.append(
            PlanPhase(
                phase_name=p.get("phase_name", ""),
                phase_description=p.get("phase_description", ""),
                steps=steps,
            )
        )

    governance = []
    for g in raw.get("governance_methods", []):
        governance.append(
            GovernanceMethod(
                method_nid=g.get("method_nid", 0),
                method_title=g.get("method_title", ""),
                description=g.get("description", ""),
                applies_to_phases=g.get("applies_to_phases", []),
            )
        )

    return JourneyPlan(
        plan_title=raw.get("plan_title", ""),
        plan_summary=raw.get("plan_summary", ""),
        phases=phases,
        governance_methods=governance,
    )
