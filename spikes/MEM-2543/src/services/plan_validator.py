"""Structural validation for deterministic plans.

Assertion-style checks: completeness, ordering validity, groundedness,
and SA alignment. Since structure is produced by graph traversal,
these are algorithm assertions rather than post-hoc LLM output validation.
"""

import logging
import re

import networkx as nx

from src.schema.models import DeterministicPlan, ExpansionResult, PlanValidation
from src.services.content_store import ContentStore
from src.services.graph_service import get_sa_phases

logger = logging.getLogger(__name__)


class PlanValidator:
    """Validates a deterministic plan against its expansion result."""

    def __init__(self, G: nx.MultiDiGraph, content_store: ContentStore) -> None:
        self._G = G
        self._content = content_store

    def validate(
        self,
        plan: DeterministicPlan,
        expansion: ExpansionResult,
        sa_title: str | None = None,
        cycle_count: int = 0,
    ) -> PlanValidation:
        """Run all structural assertions on a deterministic plan."""
        expansion_nids = expansion.method_nids

        # Collect all nids from the plan
        plan_nids: set[int] = set()
        for phase in plan.phases:
            for step in phase.steps:
                plan_nids.add(step.nid)
        for gov in plan.governance_methods:
            plan_nids.add(gov.nid)

        # 1. Completeness: every expansion method appears in the plan
        method_completeness = (
            len(plan_nids & expansion_nids) / len(expansion_nids)
            if expansion_nids
            else 1.0
        )

        # 2. No hallucination (trivially true by construction, but assert)
        hallucinated = plan_nids - expansion_nids
        if hallucinated:
            logger.error("Hallucinated nids in deterministic plan: %s", hallucinated)

        # 3. Ordering validity: check deliverable dependency order
        ordering_violations = self._check_ordering(plan)

        # 4. Groundedness: keyword overlap between descriptions and what_is_it
        groundedness = self._compute_groundedness(plan)

        # 5. SA alignment (if sa_title provided)
        sa_alignment = {}
        if sa_title:
            sa_alignment = self._compute_sa_alignment(plan, sa_title)

        is_valid = (
            method_completeness >= 0.99  # allow tiny float rounding
            and len(hallucinated) == 0
            and ordering_violations
            <= cycle_count  # violations should only come from broken cycles
        )

        return PlanValidation(
            is_valid=is_valid,
            method_completeness=round(method_completeness, 4),
            ordering_violations=ordering_violations,
            groundedness_score=round(groundedness, 4),
            cycle_count=cycle_count,
            sa_alignment=sa_alignment,
            detail={
                "plan_method_count": len(plan_nids),
                "expansion_method_count": len(expansion_nids),
                "hallucinated_count": len(hallucinated),
                "missing_from_plan": len(expansion_nids - plan_nids),
            },
        )

    def _check_ordering(self, plan: DeterministicPlan) -> int:
        """Check that required deliverables have their creators earlier in plan order.

        Returns count of ordering violations.
        """
        # Build ordered nid list (phases first, then governance)
        method_order: list[int] = []
        for phase in plan.phases:
            for step in phase.steps:
                method_order.append(step.nid)

        nid_to_position: dict[int, int] = {
            nid: idx for idx, nid in enumerate(method_order)
        }

        # Build deliverable-to-creator index from plan steps
        deliverable_to_creator: dict[str, int] = {}
        for phase in plan.phases:
            for step in phase.steps:
                for d_title in step.creates_deliverables:
                    deliverable_to_creator[d_title] = step.nid

        violations = 0
        for phase in plan.phases:
            for step in phase.steps:
                my_pos = nid_to_position.get(step.nid, -1)
                for d_title in step.requires_deliverables:
                    creator_nid = deliverable_to_creator.get(d_title)
                    if creator_nid is not None:
                        creator_pos = nid_to_position.get(creator_nid, -1)
                        if creator_pos > my_pos:
                            violations += 1

        return violations

    def _compute_groundedness(self, plan: DeterministicPlan) -> float:
        """Compute keyword overlap between plan descriptions and source content."""
        scores: list[float] = []

        for phase in plan.phases:
            for step in phase.steps:
                source = self._content.get_what_is_it(step.nid)
                why = self._content.get_text(step.nid, "why_do_you_need_it")
                source_text = f"{source} {why}"
                if not source_text.strip():
                    continue
                scores.append(_keyword_overlap(step.description, source_text))

        for gov in plan.governance_methods:
            source = self._content.get_what_is_it(gov.nid)
            if not source:
                continue
            scores.append(_keyword_overlap(gov.description, source))

        return sum(scores) / len(scores) if scores else 0.0

    def _compute_sa_alignment(
        self,
        plan: DeterministicPlan,
        sa_title: str,
    ) -> dict:
        """Compare plan phases against SA ground truth phases.

        Returns dict with phase_accuracy, method_overlap, missing, extra.
        """
        sa_phases = get_sa_phases(self._G, sa_title)
        if not sa_phases:
            return {"error": f"No phases found for SA: {sa_title}"}

        # Build SA nid -> phase lookup
        sa_nid_to_phase: dict[int, str] = {}
        sa_all_nids: set[int] = set()
        for phase_name, nids in sa_phases.items():
            for nid in nids:
                sa_nid_to_phase[nid] = phase_name
                sa_all_nids.add(nid)

        # Plan nid -> phase
        plan_nid_to_phase: dict[int, str] = {}
        plan_all_nids: set[int] = set()
        for phase in plan.phases:
            for step in phase.steps:
                plan_nid_to_phase[step.nid] = step.phase
                plan_all_nids.add(step.nid)
        for gov in plan.governance_methods:
            plan_all_nids.add(gov.nid)

        # Method overlap
        overlap = plan_all_nids & sa_all_nids
        missing = sa_all_nids - plan_all_nids
        extra = plan_all_nids - sa_all_nids

        # Phase accuracy: for methods in both, check phase match
        phase_matches = 0
        phase_checked = 0
        for nid in overlap:
            if nid in sa_nid_to_phase and nid in plan_nid_to_phase:
                phase_checked += 1
                if plan_nid_to_phase[nid] == sa_nid_to_phase[nid]:
                    phase_matches += 1

        phase_accuracy = phase_matches / phase_checked if phase_checked else 1.0

        return {
            "phase_accuracy": round(phase_accuracy, 4),
            "method_overlap": len(overlap),
            "method_overlap_pct": (
                round(len(overlap) / len(sa_all_nids), 4) if sa_all_nids else 1.0
            ),
            "missing_from_plan": len(missing),
            "extra_in_plan": len(extra),
            "sa_method_count": len(sa_all_nids),
            "plan_method_count": len(plan_all_nids),
        }


def _keyword_overlap(text_a: str, text_b: str) -> float:
    """Compute keyword overlap between two texts (fraction of A's keywords in B)."""
    kw_a = set(re.findall(r"[a-zA-Z]{4,}", text_a.lower()))
    kw_b = set(re.findall(r"[a-zA-Z]{4,}", text_b.lower()))
    stop = {
        "this",
        "that",
        "with",
        "from",
        "have",
        "been",
        "will",
        "would",
        "could",
        "should",
        "their",
        "there",
        "what",
        "when",
        "which",
        "provide",
        "include",
        "following",
        "based",
        "using",
        "across",
        "ensure",
        "need",
        "also",
    }
    kw_a -= stop
    kw_b -= stop
    if not kw_a or not kw_b:
        return 0.0
    return len(kw_a & kw_b) / len(kw_a)
