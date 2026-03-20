"""Evaluator: compares expansion results against SA ground truth.

Metrics per SA: method precision/recall/F1, method group recall,
phase accuracy, cross-cutting inclusion, dependency completeness,
variant accuracy.
"""

import logging

import networkx as nx

from src.schema.models import EvaluationMetrics, EvaluationResponse, ExpansionResult
from src.evaluation.ground_truth import SAGroundTruth
from src.services.graph_service import (
    get_method_creates,
    get_method_group_for_nid,
    get_method_requires,
)

logger = logging.getLogger(__name__)


class Evaluator:
    def __init__(self, G: nx.MultiDiGraph) -> None:
        self._G = G

    def evaluate(
        self,
        result: ExpansionResult,
        truth: SAGroundTruth,
        decider_name: str = "",
    ) -> EvaluationResponse:
        """Evaluate a single expansion result against ground truth."""
        result_nids = {s.nid for s in result.steps}
        truth_nids = truth.method_nids

        correct = result_nids & truth_nids
        extra = result_nids - truth_nids
        missing = truth_nids - result_nids

        precision = len(correct) / len(result_nids) if result_nids else 0.0
        recall = len(correct) / len(truth_nids) if truth_nids else 0.0
        f1 = (
            2 * precision * recall / (precision + recall)
            if (precision + recall) > 0
            else 0.0
        )

        # Method group precision and recall
        result_groups = {s.method_group for s in result.steps}
        truth_groups = truth.method_groups
        group_correct = result_groups & truth_groups
        group_precision = (
            len(group_correct) / len(result_groups) if result_groups else 0.0
        )
        group_recall = (
            len(group_correct) / len(truth_groups) if truth_groups else 0.0
        )

        # Phase accuracy: for methods in both result and truth, check phase placement
        phase_accuracy = self._compute_phase_accuracy(result, truth)

        # Cross-cutting recall
        result_cross = {s.nid for s in result.steps if s.is_cross_cutting}
        truth_cross = truth.cross_cutting_nids
        cross_recall = (
            len(result_cross & truth_cross) / len(truth_cross)
            if truth_cross
            else 0.0
        )

        # Dependency completeness: % of required deliverables with a creator in plan
        dep_completeness = self._compute_dependency_completeness(result)

        # Variant accuracy: of truth variants, how many did we get
        result_variants = {s.nid for s in result.steps if s.is_variant}
        truth_variants = truth.variant_nids
        variant_accuracy = (
            len(result_variants & truth_variants) / len(truth_variants)
            if truth_variants
            else 1.0
        )

        metrics = EvaluationMetrics(
            method_precision=round(precision, 4),
            method_recall=round(recall, 4),
            method_f1=round(f1, 4),
            method_group_precision=round(group_precision, 4),
            method_group_recall=round(group_recall, 4),
            phase_accuracy=round(phase_accuracy, 4),
            cross_cutting_recall=round(cross_recall, 4),
            dependency_completeness=round(dep_completeness, 4),
            variant_accuracy=round(variant_accuracy, 4),
            methods_in_result=len(result_nids),
            methods_in_truth=len(truth_nids),
            methods_correct=len(correct),
            methods_extra=len(extra),
            methods_missing=len(missing),
            groups_in_truth=len(truth_groups),
            groups_in_result=len(result_groups),
            groups_correct=len(group_correct),
        )

        # Build missing/extra detail lists
        missing_detail = [
            {"nid": nid, "title": self._G.nodes.get(nid, {}).get("title", "")}
            for nid in sorted(missing)
        ]
        extra_detail = [
            {"nid": nid, "title": self._G.nodes.get(nid, {}).get("title", "")}
            for nid in sorted(extra)
        ]

        return EvaluationResponse(
            sa_title=truth.sa_title,
            metrics=metrics,
            missing_methods=missing_detail,
            extra_methods=extra_detail,
            decider_used=decider_name,
        )

    def evaluate_all(
        self,
        results: dict[str, ExpansionResult],
        truths: dict[str, SAGroundTruth],
        decider_name: str = "",
    ) -> dict[str, EvaluationResponse]:
        """Evaluate multiple SAs."""
        evaluations = {}
        for sa_title in sorted(truths.keys()):
            if sa_title not in results:
                logger.warning("No result for SA: %s", sa_title)
                continue
            evaluations[sa_title] = self.evaluate(
                results[sa_title], truths[sa_title], decider_name
            )
        return evaluations

    def summary_report(
        self, evaluations: dict[str, EvaluationResponse]
    ) -> dict:
        """Aggregate metrics across all evaluated SAs."""
        if not evaluations:
            return {"error": "No evaluations"}

        metrics_keys = [
            "method_precision",
            "method_recall",
            "method_f1",
            "method_group_precision",
            "method_group_recall",
            "phase_accuracy",
            "cross_cutting_recall",
            "dependency_completeness",
            "variant_accuracy",
        ]

        totals: dict[str, float] = {k: 0.0 for k in metrics_keys}
        count = len(evaluations)

        for ev in evaluations.values():
            for k in metrics_keys:
                totals[k] += getattr(ev.metrics, k)

        averages = {k: round(v / count, 4) for k, v in totals.items()}

        # Min/max for key metrics
        recalls = [ev.metrics.method_recall for ev in evaluations.values()]
        precisions = [ev.metrics.method_precision for ev in evaluations.values()]
        f1s = [ev.metrics.method_f1 for ev in evaluations.values()]

        total_correct = sum(ev.metrics.methods_correct for ev in evaluations.values())
        total_truth = sum(ev.metrics.methods_in_truth for ev in evaluations.values())
        total_result = sum(ev.metrics.methods_in_result for ev in evaluations.values())

        return {
            "sa_count": count,
            "averages": averages,
            "recall_range": {"min": min(recalls), "max": max(recalls)},
            "precision_range": {"min": min(precisions), "max": max(precisions)},
            "f1_range": {"min": min(f1s), "max": max(f1s)},
            "total_correct": total_correct,
            "total_truth_methods": total_truth,
            "total_result_methods": total_result,
            "micro_recall": round(total_correct / total_truth, 4) if total_truth else 0,
            "micro_precision": round(total_correct / total_result, 4) if total_result else 0,
        }

    # ------------------------------------------------------------------
    # Internal metric computations
    # ------------------------------------------------------------------

    def _compute_phase_accuracy(
        self, result: ExpansionResult, truth: SAGroundTruth
    ) -> float:
        """For methods in both result and truth, check phase placement match."""
        if not truth.phases:
            return 1.0

        # Build truth phase lookup: nid -> set of phase names
        truth_phase_lookup: dict[int, set[str]] = {}
        for phase_name, nids in truth.phases.items():
            for nid in nids:
                truth_phase_lookup.setdefault(nid, set()).add(phase_name)

        # Check result steps
        matched = 0
        checked = 0
        for step in result.steps:
            if step.nid in truth_phase_lookup:
                checked += 1
                if step.phase_placement in truth_phase_lookup[step.nid]:
                    matched += 1
                elif not step.phase_placement:
                    # No phase assigned in result — count as partial match
                    # (phase assignment happens at synthesis, not expansion)
                    matched += 0.5

        return matched / checked if checked else 1.0

    def _compute_dependency_completeness(self, result: ExpansionResult) -> float:
        """% of required deliverables that have a creator method in the plan."""
        result_nids = {s.nid for s in result.steps}

        all_required = set()
        all_available = set()

        for step in result.steps:
            # Deliverables this method requires
            required = get_method_requires(self._G, step.nid)
            for d_nid, _ in required:
                all_required.add(d_nid)

            # Deliverables this method creates
            created = get_method_creates(self._G, step.nid)
            all_available.update(created)

        if not all_required:
            return 1.0

        satisfied = all_required & all_available
        return len(satisfied) / len(all_required)
