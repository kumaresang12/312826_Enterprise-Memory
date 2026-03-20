"""Benchmark tests from CLAUDE.md evaluation criteria.

5 benchmarks:
1. Custom plan test — novel query → structurally valid plan
2. SA benchmark — reconstruct all 27 SAs
3. Variant selection — correct variant given engagement context
4. Dependency completeness — no unresolved required inputs
5. Gap detection — independently needed methods identified
"""

import logging

import networkx as nx

from src.evaluation.evaluator import Evaluator
from src.evaluation.ground_truth import (
    SAGroundTruth,
    build_sa_query,
    extract_all_ground_truths,
)
from src.evaluation.subset_ground_truth import SubsetGroundTruth, extract_all_subsets
from src.schema.models import EvaluationResponse, ExpansionResult
from src.services.content_store import ContentStore
from src.services.decision_functions import (
    AcceptAllDecider,
    ExpansionDecider,
    GroundTruthDecider,
    KeywordDecider,
    LLMDecider,
)
from src.services.expansion_engine import ExpansionEngine
from src.services.graph_service import (
    get_all_method_groups,
    get_method_creates,
    get_method_requires,
    get_sa_variant_nids,
)

logger = logging.getLogger(__name__)


class BenchmarkRunner:
    def __init__(self, G: nx.MultiDiGraph, content_store: ContentStore) -> None:
        self._G = G
        self._content = content_store
        self._evaluator = Evaluator(G)

    def run_all(self, decider_name: str = "llm") -> dict:
        """Run all 7 benchmarks and return combined results.

        Benchmark 2 caches expansion results for reuse by Benchmarks 3-5,
        reducing total expansion runs from 108 to ~39.
        """
        results = {}

        logger.info("=== Benchmark 1: Custom plan test ===")
        results["custom_plan"] = self.benchmark_custom_plan(decider_name)

        logger.info("=== Benchmark 2: SA benchmark ===")
        b2 = self.benchmark_sa_reconstruction(decider_name)
        results["sa_benchmark"] = b2
        cached = b2.get("_cached_results")  # {sa_title: ExpansionResult}

        logger.info("=== Benchmark 3: Variant selection (using cached results) ===")
        results["variant_selection"] = self.benchmark_variant_selection(
            decider_name, cached_results=cached
        )

        logger.info("=== Benchmark 4: Dependency completeness (using cached results) ===")
        results["dependency_completeness"] = self.benchmark_dependency_completeness(
            decider_name, cached_results=cached
        )

        logger.info("=== Benchmark 5: Gap detection (using cached results) ===")
        results["gap_detection"] = self.benchmark_gap_detection(
            decider_name, cached_results=cached
        )

        logger.info("=== Benchmark 6: Subset evaluation ===")
        results["subset_evaluation"] = self.benchmark_subset_evaluation(decider_name)

        logger.info("=== Benchmark 7: Expansion approach comparison ===")
        results["expansion_approaches"] = self.benchmark_expansion_approaches(decider_name)

        # Strip internal cache from serialisable output
        results["sa_benchmark"].pop("_cached_results", None)

        return results

    # ------------------------------------------------------------------
    # Benchmark 1: Custom plan test
    # ------------------------------------------------------------------

    def benchmark_custom_plan(self, decider_name: str = "llm") -> dict:
        """Novel engagement queries → structurally valid plans."""
        novel_queries = [
            (
                "We are implementing a new CRM system with Salesforce for a "
                "retail client, including data migration from legacy systems "
                "and custom integrations with their ERP."
            ),
            (
                "We need to modernize a bank's core systems by migrating "
                "on-premise applications to AWS while ensuring regulatory "
                "compliance and zero downtime."
            ),
            (
                "We are setting up an AI-powered customer service platform "
                "with chatbots and agent assistance tools, including model "
                "training, testing, and responsible AI governance."
            ),
        ]

        results = []
        for query in novel_queries:
            decider = self._make_decider(decider_name)
            engine = ExpansionEngine(self._G, self._content, decider)
            groups = get_all_method_groups(self._G)
            selected = decider.scope_method_groups(query, groups)

            result = engine.run(query, selected)

            # Structural validity checks
            valid = {
                "has_methods": result.method_count > 0,
                "has_multiple_groups": len(result.selected_groups) > 1,
                "has_roots": any(
                    s.expansion_phase == "root" for s in result.steps
                ),
                "unresolved_ratio": (
                    len(result.unresolved_deliverables) / result.method_count
                    if result.method_count
                    else 1.0
                ),
            }

            results.append(
                {
                    "query": query[:80] + "...",
                    "method_count": result.method_count,
                    "groups_selected": len(result.selected_groups),
                    "validity": valid,
                }
            )

        return {
            "test": "custom_plan",
            "decider": decider_name,
            "queries_tested": len(results),
            "results": results,
        }

    # ------------------------------------------------------------------
    # Benchmark 2: SA reconstruction
    # ------------------------------------------------------------------

    def benchmark_sa_reconstruction(self, decider_name: str = "llm") -> dict:
        """Reconstruct all 27 SAs and evaluate.

        Returns cached expansion results under '_cached_results' key for
        reuse by Benchmarks 3-5.
        """
        truths = extract_all_ground_truths(self._G)
        sa_results: dict[str, ExpansionResult] = {}
        sa_evals: dict[str, EvaluationResponse] = {}
        sa_decider_stats: dict[str, dict] = {}

        for sa_title, truth in sorted(truths.items()):
            query = build_sa_query(sa_title)

            if decider_name == "ground_truth":
                decider = GroundTruthDecider(truth.method_nids, truth.method_groups)
                selected = sorted(truth.method_groups)
            else:
                decider = self._make_decider(decider_name)
                groups = get_all_method_groups(self._G)
                selected = decider.scope_method_groups(query, groups)

            engine = ExpansionEngine(self._G, self._content, decider)
            result = engine.run(query, selected)
            sa_results[sa_title] = result

            # Capture LLM decider stats if available
            if isinstance(decider, LLMDecider):
                sa_decider_stats[sa_title] = decider.stats

            ev = self._evaluator.evaluate(result, truth, decider_name)
            sa_evals[sa_title] = ev
            logger.info(
                "  %s: P=%.3f R=%.3f F1=%.3f (%d/%d)",
                sa_title,
                ev.metrics.method_precision,
                ev.metrics.method_recall,
                ev.metrics.method_f1,
                ev.metrics.methods_correct,
                ev.metrics.methods_in_truth,
            )

        summary = self._evaluator.summary_report(sa_evals)

        # Per-SA detail
        per_sa = {}
        for sa_title, ev in sa_evals.items():
            entry = {
                "precision": ev.metrics.method_precision,
                "recall": ev.metrics.method_recall,
                "f1": ev.metrics.method_f1,
                "method_group_precision": ev.metrics.method_group_precision,
                "method_group_recall": ev.metrics.method_group_recall,
                "variant_accuracy": ev.metrics.variant_accuracy,
                "dependency_completeness": ev.metrics.dependency_completeness,
                "cross_cutting_recall": ev.metrics.cross_cutting_recall,
                "correct": ev.metrics.methods_correct,
                "truth": ev.metrics.methods_in_truth,
                "result": ev.metrics.methods_in_result,
                "missing": ev.metrics.methods_missing,
                "extra": ev.metrics.methods_extra,
            }
            if sa_title in sa_decider_stats:
                entry["decider_stats"] = sa_decider_stats[sa_title]
            per_sa[sa_title] = entry

        return {
            "test": "sa_benchmark",
            "decider": decider_name,
            "summary": summary,
            "per_sa": per_sa,
            "_cached_results": sa_results,
        }

    # ------------------------------------------------------------------
    # Benchmark 3: Variant selection
    # ------------------------------------------------------------------

    def benchmark_variant_selection(
        self,
        decider_name: str = "llm",
        cached_results: dict[str, ExpansionResult] | None = None,
    ) -> dict:
        """Test correct variant selection given engagement context."""
        truths = extract_all_ground_truths(self._G)

        # Focus on SAs with variants
        variant_results = []
        for sa_title, truth in sorted(truths.items()):
            if not truth.variant_nids:
                continue

            # Use cached result if available
            if cached_results and sa_title in cached_results:
                result = cached_results[sa_title]
            else:
                query = build_sa_query(sa_title)
                if decider_name == "ground_truth":
                    decider = GroundTruthDecider(truth.method_nids, truth.method_groups)
                    selected = sorted(truth.method_groups)
                else:
                    decider = self._make_decider(decider_name)
                    groups = get_all_method_groups(self._G)
                    selected = decider.scope_method_groups(query, groups)
                engine = ExpansionEngine(self._G, self._content, decider)
                result = engine.run(query, selected)

            result_nids = {s.nid for s in result.steps}
            result_variants = result_nids & truth.variant_nids
            accuracy = (
                len(result_variants) / len(truth.variant_nids)
                if truth.variant_nids
                else 1.0
            )

            variant_results.append(
                {
                    "sa_title": sa_title,
                    "truth_variants": len(truth.variant_nids),
                    "correct_variants": len(result_variants),
                    "accuracy": round(accuracy, 4),
                }
            )

        avg_accuracy = (
            sum(r["accuracy"] for r in variant_results) / len(variant_results)
            if variant_results
            else 0.0
        )

        return {
            "test": "variant_selection",
            "decider": decider_name,
            "sas_with_variants": len(variant_results),
            "average_accuracy": round(avg_accuracy, 4),
            "per_sa": variant_results,
        }

    # ------------------------------------------------------------------
    # Benchmark 4: Dependency completeness
    # ------------------------------------------------------------------

    def benchmark_dependency_completeness(
        self,
        decider_name: str = "llm",
        cached_results: dict[str, ExpansionResult] | None = None,
    ) -> dict:
        """Check that no required deliverables are unresolved."""
        truths = extract_all_ground_truths(self._G)
        dep_results = []

        for sa_title, truth in sorted(truths.items()):
            # Use cached result if available
            if cached_results and sa_title in cached_results:
                result = cached_results[sa_title]
            else:
                query = build_sa_query(sa_title)
                if decider_name == "ground_truth":
                    decider = GroundTruthDecider(truth.method_nids, truth.method_groups)
                    selected = sorted(truth.method_groups)
                else:
                    decider = self._make_decider(decider_name)
                    groups = get_all_method_groups(self._G)
                    selected = decider.scope_method_groups(query, groups)
                engine = ExpansionEngine(self._G, self._content, decider)
                result = engine.run(query, selected)

            # Compute dependency completeness
            all_required = set()
            all_available = set()
            for step in result.steps:
                for d_nid, _ in get_method_requires(self._G, step.nid):
                    all_required.add(d_nid)
                all_available.update(get_method_creates(self._G, step.nid))

            satisfied = all_required & all_available
            completeness = len(satisfied) / len(all_required) if all_required else 1.0

            dep_results.append(
                {
                    "sa_title": sa_title,
                    "required": len(all_required),
                    "satisfied": len(satisfied),
                    "unresolved": len(all_required - all_available),
                    "completeness": round(completeness, 4),
                }
            )

        avg_completeness = (
            sum(r["completeness"] for r in dep_results) / len(dep_results)
            if dep_results
            else 0.0
        )

        return {
            "test": "dependency_completeness",
            "decider": decider_name,
            "average_completeness": round(avg_completeness, 4),
            "per_sa": dep_results,
        }

    # ------------------------------------------------------------------
    # Benchmark 5: Gap detection
    # ------------------------------------------------------------------

    def benchmark_gap_detection(
        self,
        decider_name: str = "llm",
        cached_results: dict[str, ExpansionResult] | None = None,
    ) -> dict:
        """Test whether independently needed methods are identified."""
        truths = extract_all_ground_truths(self._G)
        gap_results = []

        for sa_title, truth in sorted(truths.items()):
            # Use cached result if available
            if cached_results and sa_title in cached_results:
                result = cached_results[sa_title]
            else:
                query = build_sa_query(sa_title)
                if decider_name == "ground_truth":
                    decider = GroundTruthDecider(truth.method_nids, truth.method_groups)
                    selected = sorted(truth.method_groups)
                else:
                    decider = self._make_decider(decider_name)
                    groups = get_all_method_groups(self._G)
                    selected = decider.scope_method_groups(query, groups)
                engine = ExpansionEngine(self._G, self._content, decider)
                result = engine.run(query, selected)

            gap_steps = [s for s in result.steps if s.expansion_phase == "gap"]

            gap_results.append(
                {
                    "sa_title": sa_title,
                    "total_methods": result.method_count,
                    "gap_methods": len(gap_steps),
                    "gap_ratio": round(
                        len(gap_steps) / result.method_count
                        if result.method_count
                        else 0.0,
                        4,
                    ),
                }
            )

        total_gaps = sum(r["gap_methods"] for r in gap_results)
        total_methods = sum(r["total_methods"] for r in gap_results)

        return {
            "test": "gap_detection",
            "decider": decider_name,
            "total_gap_methods": total_gaps,
            "total_methods": total_methods,
            "overall_gap_ratio": round(
                total_gaps / total_methods if total_methods else 0.0, 4
            ),
            "per_sa": gap_results,
        }

    # ------------------------------------------------------------------
    # Benchmark 6: Subset evaluation
    # ------------------------------------------------------------------

    def benchmark_subset_evaluation(
        self,
        decider_name: str = "llm",
        sa_titles: list[str] | None = None,
    ) -> dict:
        """Evaluate subset queries (phase, group, deliverable) against ground truth.

        Defaults to 3 representative SAs if sa_titles not specified.
        """
        if sa_titles is None:
            sa_titles = [
                "Transformation Strategy & Integrated Roadmap",
                "SAP Core",
                "Data Platform Modernization",
            ]

        subsets = extract_all_subsets(self._G, sa_titles)
        if not subsets:
            return {"test": "subset_evaluation", "error": "No subsets extracted"}

        by_type: dict[str, list[dict]] = {"phase": [], "method_group": [], "deliverable": []}

        for subset in subsets:
            if not subset.query:
                continue

            decider = self._make_decider(decider_name)
            groups = get_all_method_groups(self._G)
            selected = decider.scope_method_groups(subset.query, groups)

            engine = ExpansionEngine(self._G, self._content, decider)
            result = engine.run(subset.query, selected)

            result_nids = {s.nid for s in result.steps}
            truth_nids = subset.method_nids
            correct = result_nids & truth_nids
            precision = len(correct) / len(result_nids) if result_nids else 0.0
            recall = len(correct) / len(truth_nids) if truth_nids else 0.0
            f1 = (
                2 * precision * recall / (precision + recall)
                if (precision + recall) > 0
                else 0.0
            )

            entry = {
                "sa_title": subset.sa_title,
                "subset_name": subset.subset_name,
                "query": subset.query[:100],
                "truth_methods": len(truth_nids),
                "result_methods": len(result_nids),
                "correct": len(correct),
                "precision": round(precision, 4),
                "recall": round(recall, 4),
                "f1": round(f1, 4),
            }
            by_type[subset.subset_type].append(entry)
            logger.info(
                "  Subset %s/%s: P=%.3f R=%.3f F1=%.3f (%d/%d)",
                subset.subset_type,
                subset.subset_name[:30],
                precision,
                recall,
                f1,
                len(correct),
                len(truth_nids),
            )

        # Aggregate per subset type
        summary = {}
        for stype, entries in by_type.items():
            if not entries:
                continue
            avg_p = sum(e["precision"] for e in entries) / len(entries)
            avg_r = sum(e["recall"] for e in entries) / len(entries)
            avg_f1 = sum(e["f1"] for e in entries) / len(entries)
            summary[stype] = {
                "count": len(entries),
                "avg_precision": round(avg_p, 4),
                "avg_recall": round(avg_r, 4),
                "avg_f1": round(avg_f1, 4),
            }

        return {
            "test": "subset_evaluation",
            "decider": decider_name,
            "sa_titles": sa_titles,
            "summary_by_type": summary,
            "detail": by_type,
        }

    # ------------------------------------------------------------------
    # Benchmark 7: Expansion approach comparison
    # ------------------------------------------------------------------

    def benchmark_expansion_approaches(
        self,
        decider_name: str = "llm",
        sa_titles: list[str] | None = None,
    ) -> dict:
        """Compare forward, backward, and hybrid expansion on subset test cases.

        Runs deliverable-targeted subsets through all three modes and
        compares precision/recall/F1.
        """
        if sa_titles is None:
            sa_titles = [
                "Transformation Strategy & Integrated Roadmap",
                "SAP Core",
                "Data Platform Modernization",
            ]

        # Only use deliverable subsets (backward needs a target)
        subsets = [
            s
            for s in extract_all_subsets(self._G, sa_titles)
            if s.subset_type == "deliverable" and s.query
        ]

        if not subsets:
            return {"test": "expansion_approaches", "error": "No deliverable subsets found"}

        results_by_mode: dict[str, list[dict]] = {
            "forward": [],
            "backward": [],
            "hybrid": [],
        }

        for subset in subsets[:9]:  # Limit to 9 for tractability
            truth_nids = subset.method_nids

            # Find the target deliverable nid from the subset name
            target_d_nid = None
            for nid, attrs in self._G.nodes(data=True):
                if (
                    attrs.get("bundle") == "deliverable"
                    and attrs.get("title", "") == subset.subset_name
                ):
                    target_d_nid = nid
                    break

            if not target_d_nid:
                continue

            for mode in ("forward", "backward", "hybrid"):
                decider = self._make_decider(decider_name)
                engine = ExpansionEngine(self._G, self._content, decider)

                if mode == "forward":
                    groups = get_all_method_groups(self._G)
                    selected = decider.scope_method_groups(subset.query, groups)
                    result = engine.run(subset.query, selected)
                elif mode == "backward":
                    result = engine.run_backward(subset.query, target_d_nid)
                else:  # hybrid
                    groups = get_all_method_groups(self._G)
                    selected = decider.scope_method_groups(subset.query, groups)
                    result = engine.run_hybrid(subset.query, selected, target_d_nid)

                result_nids = {s.nid for s in result.steps}
                correct = result_nids & truth_nids
                precision = len(correct) / len(result_nids) if result_nids else 0.0
                recall = len(correct) / len(truth_nids) if truth_nids else 0.0
                f1 = (
                    2 * precision * recall / (precision + recall)
                    if (precision + recall) > 0
                    else 0.0
                )

                results_by_mode[mode].append(
                    {
                        "sa_title": subset.sa_title,
                        "deliverable": subset.subset_name[:60],
                        "truth_methods": len(truth_nids),
                        "result_methods": len(result_nids),
                        "precision": round(precision, 4),
                        "recall": round(recall, 4),
                        "f1": round(f1, 4),
                    }
                )

        # Summary per mode
        summary = {}
        for mode, entries in results_by_mode.items():
            if not entries:
                continue
            summary[mode] = {
                "count": len(entries),
                "avg_precision": round(
                    sum(e["precision"] for e in entries) / len(entries), 4
                ),
                "avg_recall": round(
                    sum(e["recall"] for e in entries) / len(entries), 4
                ),
                "avg_f1": round(sum(e["f1"] for e in entries) / len(entries), 4),
            }

        return {
            "test": "expansion_approaches",
            "decider": decider_name,
            "summary_by_mode": summary,
            "detail": results_by_mode,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _make_decider(self, name: str) -> ExpansionDecider:
        if name == "accept_all":
            return AcceptAllDecider()
        elif name == "keyword":
            return KeywordDecider()
        elif name == "llm":
            return LLMDecider()
        else:
            raise ValueError(
                f"Unknown decider: {name}. Use 'accept_all', 'keyword', or 'llm'."
            )
