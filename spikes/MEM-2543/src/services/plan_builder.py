"""Deterministic plan builder — graph-driven structure with grounded descriptions.

Phase 6a: Topological sort on deliverable-level DAG, phase assignment from graph.
Phase 6b: Description generation (raw content or batch LLM contextualisation).
Phase 6c: Output formatting (DeterministicPlan + flat JSON array).
"""

import logging
from collections import defaultdict

import networkx as nx

from src.schema.models import (
    DeterministicPlan,
    DeterministicPlanPhase,
    DeterministicPlanStep,
    ExpansionResult,
    ExpansionStep,
    GovernanceMethodEntry,
    PlanBuildResult,
    PlanValidation,
)
from src.services.content_store import ContentStore
from src.services.graph_service import (
    get_method_phases,
    get_sa_phases,
)
from src.services.llm_service import complete_json

logger = logging.getLogger(__name__)

# Max methods per LLM batch for description contextualisation
_LLM_BATCH_SIZE = 70
# Max tokens per what_is_it snippet sent to LLM
_SNIPPET_MAX_CHARS = 600


class PlanBuilder:
    """Builds deterministic plans from expansion results using graph structure."""

    def __init__(
        self,
        G: nx.MultiDiGraph,
        content_store: ContentStore,
    ) -> None:
        self._G = G
        self._content = content_store

    def build(
        self,
        expansion_result: ExpansionResult,
        query: str,
        sa_title: str | None = None,
        contextualize: bool = True,
    ) -> PlanBuildResult:
        """Build a deterministic plan from expansion result.

        Args:
            expansion_result: Output of the expansion engine.
            query: Original user query.
            sa_title: Optional SA title for authoritative phase mapping.
            contextualize: If True, use LLM to contextualise descriptions.

        Returns:
            PlanBuildResult with plan, flat_plan, validation, and description source.
        """
        steps = expansion_result.steps
        if not steps:
            empty_plan = DeterministicPlan(query=query, method_count=0)
            return PlanBuildResult(
                plan=empty_plan,
                flat_plan=[],
                validation=PlanValidation(is_valid=True, method_completeness=1.0),
                description_source="raw_content",
            )

        # Phase 6a: Deterministic ordering
        sorted_nids, cycle_count = self._topological_sort(steps)
        phase_map = self._assign_phases(steps, sa_title)

        # Phase 6b: Description generation
        description_source = "raw_content"
        descriptions = self._raw_descriptions(steps)
        if contextualize:
            llm_descriptions = self._batch_contextualize(steps, query)
            if llm_descriptions:
                descriptions.update(llm_descriptions)
                description_source = "llm_contextualized"

        # Phase 6c: Build structured output
        plan = self._assemble_plan(steps, sorted_nids, phase_map, descriptions, query)

        flat_plan = to_flat_plan(plan)

        # Validation
        validation = self._validate(plan, expansion_result, sa_title, cycle_count)

        return PlanBuildResult(
            plan=plan,
            flat_plan=flat_plan,
            validation=validation,
            description_source=description_source,
        )

    # ------------------------------------------------------------------
    # Phase 6a: Deterministic ordering
    # ------------------------------------------------------------------

    def _topological_sort(self, steps: list[ExpansionStep]) -> tuple[list[int], int]:
        """Topological sort via Kahn's algorithm with group-aware tie-breaking.

        When multiple methods have in-degree 0, prefer methods from the same
        group as the most recently emitted method. This prevents interleaving
        of unrelated methods from different groups.

        Returns: (sorted_nids, cycle_count)
        """
        predecessors = _build_method_dag(steps)
        step_nids = {s.nid for s in steps}
        nid_to_group = {s.nid: s.method_group for s in steps}

        # Kahn's algorithm
        in_degree: dict[int, int] = {
            nid: len(preds & step_nids) for nid, preds in predecessors.items()
        }
        ready = sorted(nid for nid, deg in in_degree.items() if deg == 0)
        sorted_nids: list[int] = []
        cycle_count = 0
        last_group = ""

        # Build successors for efficient degree updates
        successors: dict[int, set[int]] = defaultdict(set)
        for nid, preds in predecessors.items():
            for pred in preds:
                if pred in step_nids:
                    successors[pred].add(nid)

        while ready:
            # Group-aware tie-breaking: prefer same group as last emitted
            ready.sort(key=lambda n: (0 if nid_to_group.get(n) == last_group else 1, n))
            nid = ready.pop(0)
            sorted_nids.append(nid)
            last_group = nid_to_group.get(nid, "")
            for succ in sorted(successors.get(nid, [])):
                in_degree[succ] -= 1
                if in_degree[succ] == 0:
                    ready.append(succ)

        # Handle cycles: add remaining nodes by breaking min-degree edges
        remaining = [nid for nid in in_degree if nid not in set(sorted_nids)]
        if remaining:
            cycle_count = len(remaining)
            logger.warning(
                "Topological sort: %d methods in cycles, breaking by min remaining deps",
                cycle_count,
            )
            # Sort remaining by in_degree ascending (break smallest deps first)
            remaining.sort(key=lambda n: (in_degree.get(n, 0), n))
            sorted_nids.extend(remaining)

        return sorted_nids, cycle_count

    def _assign_phases(
        self,
        steps: list[ExpansionStep],
        sa_title: str | None = None,
    ) -> dict[int, str]:
        """Assign phase names to each method.

        If sa_title provided, use authoritative SA phase mapping.
        Otherwise, use majority-vote heuristic from all in_phase edges.
        """
        phase_map: dict[int, str] = {}

        if sa_title:
            sa_phases = get_sa_phases(self._G, sa_title)
            # Invert: nid -> phase_name
            nid_to_phase: dict[int, str] = {}
            for phase_name, nids in sa_phases.items():
                for nid in nids:
                    nid_to_phase[nid] = phase_name
            for step in steps:
                if step.is_cross_cutting:
                    continue
                phase_map[step.nid] = nid_to_phase.get(step.nid, "")

        # Fill gaps with majority-vote heuristic, then dependency inference
        step_lookup = {s.nid: s for s in steps}
        for step in steps:
            if step.is_cross_cutting:
                continue
            if step.nid in phase_map and phase_map[step.nid]:
                continue
            phases = get_method_phases(self._G, step.nid)
            if phases:
                phase_map[step.nid] = phases[0]
            else:
                # Infer from dependency chain: inherit phase from predecessor
                inferred = self._infer_phase_from_deps(step, step_lookup, phase_map)
                phase_map[step.nid] = inferred if inferred else "General"

        return phase_map

    @staticmethod
    def _infer_phase_from_deps(
        step: ExpansionStep,
        step_lookup: dict[int, ExpansionStep],
        phase_map: dict[int, str],
    ) -> str | None:
        """Infer phase from dependency chain: inherit from the closest predecessor."""
        for dep_nid in reversed(step.dependency_chain):
            phase = phase_map.get(dep_nid)
            if phase:
                return phase
        return None

    # ------------------------------------------------------------------
    # Phase 6b: Description generation
    # ------------------------------------------------------------------

    def _raw_descriptions(self, steps: list[ExpansionStep]) -> dict[int, str]:
        """Get what_is_it content directly from ContentStore."""
        descriptions: dict[int, str] = {}
        for step in steps:
            what = self._content.get_what_is_it(step.nid)
            descriptions[step.nid] = what if what else step.title
        return descriptions

    def _batch_contextualize(
        self,
        steps: list[ExpansionStep],
        query: str,
    ) -> dict[int, str] | None:
        """Single LLM call to contextualise all method descriptions.

        Returns {nid: description} or None on failure.
        """
        non_gov = [s for s in steps if not s.is_cross_cutting]
        gov = [s for s in steps if s.is_cross_cutting]
        all_steps = non_gov + gov

        if not all_steps:
            return None

        # Build batches
        all_descriptions: dict[int, str] = {}
        for batch_start in range(0, len(all_steps), _LLM_BATCH_SIZE):
            batch = all_steps[batch_start : batch_start + _LLM_BATCH_SIZE]
            result = self._contextualize_batch(batch, query)
            if result:
                all_descriptions.update(result)
            else:
                logger.warning(
                    "LLM batch contextualisation failed for batch starting at %d",
                    batch_start,
                )
                return None

        return all_descriptions

    def _contextualize_batch(
        self,
        batch: list[ExpansionStep],
        query: str,
    ) -> dict[int, str] | None:
        """Contextualise a single batch of methods via LLM."""
        # Build method table
        rows = []
        for step in batch:
            what = self._content.get_what_is_it(step.nid)
            snippet = (
                (what[:_SNIPPET_MAX_CHARS] + "...")
                if len(what) > _SNIPPET_MAX_CHARS
                else what
            )
            rows.append(f"- nid={step.nid} | {step.title} | {snippet}")

        method_table = "\n".join(rows)

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a methodology expert. For each method listed below, write a "
                    "1-2 sentence description contextualised for the given engagement. "
                    "Use ONLY information from the provided content — do not invent details. "
                    "Return a JSON object mapping nid (as string key) to description string."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"## Engagement\n{query}\n\n"
                    f"## Methods\n{method_table}\n\n"
                    'Return JSON: {"<nid>": "<description>", ...}'
                ),
            },
        ]

        try:
            raw = complete_json(
                messages=messages,
                temperature=0.0,
                max_tokens=8192,
            )
            # Parse: keys may be string nids
            descriptions: dict[int, str] = {}
            for key, value in raw.items():
                try:
                    nid = int(key)
                    if isinstance(value, str) and value.strip():
                        descriptions[nid] = value.strip()
                except (ValueError, TypeError):
                    continue

            logger.info(
                "LLM contextualised %d/%d methods", len(descriptions), len(batch)
            )
            return descriptions
        except Exception:
            logger.exception("LLM batch contextualisation failed")
            return None

    # ------------------------------------------------------------------
    # Phase 6c: Assemble structured output
    # ------------------------------------------------------------------

    def _assemble_plan(
        self,
        steps: list[ExpansionStep],
        sorted_nids: list[int],
        phase_map: dict[int, str],
        descriptions: dict[int, str],
        query: str,
    ) -> DeterministicPlan:
        """Assemble the DeterministicPlan from sorted methods and phase assignments."""
        step_lookup = {s.nid: s for s in steps}

        # Separate governance
        governance_nids = {s.nid for s in steps if s.is_cross_cutting}

        # Build phases: collect methods by phase in topological order
        phase_steps: dict[str, list[int]] = defaultdict(list)
        phase_first_idx: dict[str, int] = {}

        for idx, nid in enumerate(sorted_nids):
            if nid in governance_nids:
                continue
            phase_name = phase_map.get(nid, "General")
            phase_steps[phase_name].append(nid)
            if phase_name not in phase_first_idx:
                phase_first_idx[phase_name] = idx

        # Order phases by first appearance in topological sort
        ordered_phases = sorted(phase_first_idx, key=lambda p: phase_first_idx[p])

        # Build plan phases
        plan_phases: list[DeterministicPlanPhase] = []
        global_step = 1
        for phase_order, phase_name in enumerate(ordered_phases, start=1):
            phase_method_nids = phase_steps[phase_name]
            det_steps: list[DeterministicPlanStep] = []
            for nid in phase_method_nids:
                exp_step = step_lookup.get(nid)
                if not exp_step:
                    continue
                det_steps.append(
                    DeterministicPlanStep(
                        step_number=global_step,
                        nid=nid,
                        title=exp_step.title,
                        method_group=exp_step.method_group,
                        phase=phase_name,
                        description=descriptions.get(nid, exp_step.title),
                        creates_deliverables=self._deliverable_titles(
                            exp_step.creates_deliverables
                        ),
                        requires_deliverables=self._deliverable_titles(
                            exp_step.requires_deliverables
                        ),
                        is_variant=exp_step.is_variant,
                        expansion_phase=exp_step.expansion_phase,
                    )
                )
                global_step += 1
            plan_phases.append(
                DeterministicPlanPhase(
                    phase_name=phase_name,
                    phase_order=phase_order,
                    steps=det_steps,
                )
            )

        # Build governance entries
        governance_entries: list[GovernanceMethodEntry] = []
        for nid in sorted_nids:
            if nid not in governance_nids:
                continue
            exp_step = step_lookup.get(nid)
            if not exp_step:
                continue
            governance_entries.append(
                GovernanceMethodEntry(
                    nid=nid,
                    title=exp_step.title,
                    description=descriptions.get(nid, exp_step.title),
                )
            )

        method_count = sum(len(p.steps) for p in plan_phases) + len(governance_entries)

        return DeterministicPlan(
            query=query,
            method_count=method_count,
            phases=plan_phases,
            governance_methods=governance_entries,
        )

    def _deliverable_titles(self, nids: list[int]) -> list[str]:
        """Resolve deliverable nids to titles."""
        titles = []
        for nid in nids:
            title = self._content.get_title(nid)
            titles.append(title if title else f"nid={nid}")
        return titles

    # ------------------------------------------------------------------
    # Validation
    # ------------------------------------------------------------------

    def _validate(
        self,
        plan: DeterministicPlan,
        expansion: ExpansionResult,
        sa_title: str | None,
        cycle_count: int,
    ) -> PlanValidation:
        """Run structural assertions on the built plan."""
        from src.services.plan_validator import PlanValidator

        validator = PlanValidator(self._G, self._content)
        return validator.validate(plan, expansion, sa_title, cycle_count)


# ------------------------------------------------------------------
# Module-level helpers
# ------------------------------------------------------------------


def _build_method_dag(steps: list[ExpansionStep]) -> dict[int, set[int]]:
    """Build method-level DAG from deliverable dependencies within the expansion.

    For each method M, for each deliverable D in M.requires_deliverables,
    find which expansion method creates D. Add edge: creator -> M.

    Returns: {nid: set of predecessor nids}
    """
    deliverable_to_creator: dict[int, int] = {}
    for step in steps:
        for d_nid in step.creates_deliverables:
            deliverable_to_creator[d_nid] = step.nid

    predecessors: dict[int, set[int]] = {step.nid: set() for step in steps}
    for step in steps:
        for d_nid in step.requires_deliverables:
            creator = deliverable_to_creator.get(d_nid)
            if creator is not None and creator != step.nid:
                predecessors[step.nid].add(creator)

    return predecessors


def to_flat_plan(plan: DeterministicPlan) -> list[dict]:
    """Convert DeterministicPlan to flat JSON array (spike goal format)."""
    flat: list[dict] = []
    step_num = 1
    for phase in plan.phases:
        for step in phase.steps:
            flat.append(
                {
                    "phase": phase.phase_name,
                    "stepNumber": f"Step: {step_num}",
                    "stepName": step.title,
                    "stepDescription": step.description,
                }
            )
            step_num += 1
    for gov in plan.governance_methods:
        flat.append(
            {
                "phase": "Cross-Cutting Governance",
                "stepNumber": f"Step: {step_num}",
                "stepName": gov.title,
                "stepDescription": gov.description,
            }
        )
        step_num += 1
    return flat
