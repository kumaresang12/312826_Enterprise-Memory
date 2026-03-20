#!/usr/bin/env python3
"""RAG-first evaluation suite — measures retrieval-seeded expansion quality.

Runs in-process (not via HTTP API) because it needs internal traceability data
(retrieval_hits, provenance) that the API wouldn't expose.

CLI: python run_rag_evaluation.py [--phases 1,2,3,4,5,6,7,8,9] [--force] [--top-n 30]
Results saved to staging/evaluation/ after each phase.

PHASES:
  Phase 1: Top-N calibration (5 representative SAs, 7 N-values)
  Phase 2: Full benchmark (27 SAs, calibrated top-N)
  Phase 3: HyDE A/B (5 representative SAs)
  Phase 4: Comparison report (RAG vs graph-BFS vs accept_all)
  Phase 5: Subset evaluation (phase/group/deliverable queries on 5 SAs)
  Phase 6: Titles-only baseline (LLM selects from titles, no Milvus)
  Phase 7: Max-hops sweep (hops=1,2 + hops=3 from Phase 2)
  Phase 8: Retrieval-enriched expansion (ExpansionEngine + RetrievalEnrichedDecider)
  Phase 9: Calibrated expansion (CalibratedDecider with statistics-based budgets)
"""

import argparse
import json
import logging
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent / "staging" / "evaluation"

REPRESENTATIVE_SAS = [
    "Operations Managed Services (Pre-Release)",
    "Application Migration & Modernization for Rehosting",
    "Oracle Fusion Transformation (Pre-Release)",
    "SAP Core",
    "Data Platform Modernization",
]

CALIBRATION_TOP_N = [10, 20, 30, 40, 50, 75, 100]


def save_phase(name: str, data: dict) -> Path:
    """Save phase results to JSON file."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{name}.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)
    print(f"  -> Saved: {path}")
    return path


def load_phase(name: str) -> dict | None:
    """Load phase results if they exist."""
    path = OUTPUT_DIR / f"{name}.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return None


def should_run(phase_name: str, requested_phases: list[int], force: bool) -> bool:
    """Determine if a phase should run."""
    import re

    m = re.search(r"phase(\d+)", phase_name)
    phase_num = int(m.group(1)) if m else 0
    if requested_phases and phase_num not in requested_phases:
        return False
    if not force:
        existing = load_phase(phase_name)
        if existing and "error" not in existing:
            print(f"\n  Phase already complete ({phase_name}). Use --force to rerun.")
            return False
    return True


def _init_services():
    """Initialize graph, content store, milvus client, evaluator."""
    from src.evaluation.evaluator import Evaluator
    from src.services.content_store import ContentStore
    from src.services.graph_service import load_graph
    from src.services.milvus_service import get_milvus_client

    G = load_graph()
    store = ContentStore()
    client = get_milvus_client()
    evaluator = Evaluator(G)
    return G, store, client, evaluator


def _run_single_sa(
    G, store, client, evaluator, sa_title, query, top_n, use_hyde=False, max_hops=3
):
    """Run RAG pipeline for one SA and evaluate. Returns (output, eval_response, elapsed)."""
    from src.evaluation.ground_truth import extract_ground_truth
    from src.services.rag_expansion_engine import RAGExpansionEngine

    truth = extract_ground_truth(G, sa_title)

    t0 = time.time()
    engine = RAGExpansionEngine(
        G=G,
        content_store=store,
        milvus_client=client,
        top_n=top_n,
        max_completion_hops=max_hops,
        use_hyde=use_hyde,
    )
    output = engine.run(query)
    elapsed = time.time() - t0

    ev = evaluator.evaluate(output.result, truth, "rag")
    return output, ev, elapsed


def _compute_rag_metrics(output, ev, truth_nids):
    """Compute RAG-specific metrics from pipeline output.

    Includes:
    - Retrieval-only baseline (P/R/F1 from just Milvus hits, no graph completion)
    - Stratified correct/extra counts by provenance source
    - Hit rate, source counts, LLM calls
    - Retrieval survival rate (what fraction of retrieval-accepted methods
      survive to the final plan after graph completion, mandatory, and pruning)
    """
    # --- Per-source NID sets ---
    source_nids: dict[str, set[int]] = {}
    for nid, source in output.provenance.items():
        source_nids.setdefault(source, set()).add(nid)

    retrieval_nids = source_nids.get("retrieval", set())

    # --- Retrieval-only baseline (isolates Milvus contribution) ---
    retrieval_correct = retrieval_nids & truth_nids
    retrieval_only_precision = (
        len(retrieval_correct) / len(retrieval_nids) if retrieval_nids else 0.0
    )
    retrieval_only_recall = (
        len(retrieval_correct) / len(truth_nids) if truth_nids else 0.0
    )
    retrieval_only_f1 = (
        2
        * retrieval_only_precision
        * retrieval_only_recall
        / (retrieval_only_precision + retrieval_only_recall)
        if (retrieval_only_precision + retrieval_only_recall) > 0
        else 0.0
    )

    # --- Hit rate: % of truth methods in raw Milvus results (any score) ---
    hit_nids = set(output.retrieval_hits.keys())
    retrieval_hit_rate = (
        len(hit_nids & truth_nids) / len(truth_nids) if truth_nids else 0.0
    )

    # --- Retrieval survival rate: what fraction of retrieval-accepted methods
    #     are still in the final plan (after pruning, variant resolution, etc.) ---
    final_nids = {s.nid for s in output.result.steps}
    retrieval_surviving = retrieval_nids & final_nids
    retrieval_survival_rate = (
        len(retrieval_surviving) / len(retrieval_nids) if retrieval_nids else 0.0
    )

    # --- Stratified correct/extra by provenance source ---
    source_types = [
        "retrieval",
        "graph_completion",
        "mandatory",
        "variant_resolution",
        "shared_deliverable",
    ]
    stratified_correct: dict[str, int] = {}
    stratified_extra: dict[str, int] = {}
    for src in source_types:
        nids = source_nids.get(src, set())
        stratified_correct[src] = len(nids & truth_nids)
        stratified_extra[src] = len(nids - truth_nids)

    return {
        # Retrieval-only baseline (key metric — isolates Milvus)
        "retrieval_only_precision": round(retrieval_only_precision, 4),
        "retrieval_only_recall": round(retrieval_only_recall, 4),
        "retrieval_only_f1": round(retrieval_only_f1, 4),
        # Hit rate
        "retrieval_hit_rate": round(retrieval_hit_rate, 4),
        # Retrieval survival rate (new metric)
        "retrieval_survival_rate": round(retrieval_survival_rate, 4),
        # Source counts
        "retrieval_sourced": len(retrieval_nids),
        "graph_added": len(source_nids.get("graph_completion", set())),
        "mandatory_added": len(source_nids.get("mandatory", set())),
        "shared_deliverable_added": len(source_nids.get("shared_deliverable", set())),
        "variant_resolution_added": len(source_nids.get("variant_resolution", set())),
        # LLM usage
        "variant_decisions": len(output.variant_decisions),
        "llm_calls_made": output.llm_calls_made,
        # Scoped groups
        "scoped_groups": output.scoped_groups,
        # Legacy aliases (kept for backward compat with Phase 1 callers)
        "retrieval_precision": round(retrieval_only_precision, 4),
        "retrieval_recall": round(retrieval_only_recall, 4),
        # Stratified: of correct methods, how many came from each source?
        "stratified_correct": stratified_correct,
        # Stratified: of extra (wrong) methods, where did they come from?
        "stratified_extra": stratified_extra,
    }


# ============================================================
# Phase 1: Top-N Calibration
# ============================================================


def run_phase1(G, store, client, evaluator) -> dict:
    """Calibrate top-N on 5 representative SAs."""
    from src.evaluation.ground_truth import build_sa_query, extract_ground_truth

    print("\n" + "=" * 70)
    print("RAG PHASE 1: Top-N Calibration")
    print("=" * 70)

    results: dict[str, dict] = {}
    best_top_n = 30
    best_precision = 0.0

    for top_n in CALIBRATION_TOP_N:
        print(f"\n  Top-N: {top_n}")
        top_n_results = {}

        for sa_title in REPRESENTATIVE_SAS:
            query = build_sa_query(sa_title)
            truth = extract_ground_truth(G, sa_title)

            output, ev, elapsed = _run_single_sa(
                G, store, client, evaluator, sa_title, query, top_n
            )

            m = ev.metrics
            rag_metrics = _compute_rag_metrics(output, ev, truth.method_nids)

            top_n_results[sa_title] = {
                "precision": m.method_precision,
                "recall": m.method_recall,
                "f1": m.method_f1,
                "method_count": m.methods_in_result,
                "retrieval_only_precision": rag_metrics["retrieval_only_precision"],
                "retrieval_only_recall": rag_metrics["retrieval_only_recall"],
                "retrieval_only_f1": rag_metrics["retrieval_only_f1"],
                "retrieval_hit_rate": rag_metrics["retrieval_hit_rate"],
                "retrieval_survival_rate": rag_metrics["retrieval_survival_rate"],
                "retrieval_sourced": rag_metrics["retrieval_sourced"],
                "graph_added": rag_metrics["graph_added"],
                "scoped_groups": rag_metrics["scoped_groups"],
                "elapsed_s": round(elapsed, 1),
            }

            print(
                f"    {sa_title[:45]:45s}  P={m.method_precision:.3f} "
                f"R={m.method_recall:.3f} F1={m.method_f1:.3f} "
                f"({m.methods_in_result} methods) "
                f"RO_F1={rag_metrics['retrieval_only_f1']:.3f}"
            )

        # Compute averages for this top-N
        sas = list(top_n_results.values())
        n = len(sas)
        avg_p = sum(s["precision"] for s in sas) / n
        avg_r = sum(s["recall"] for s in sas) / n
        avg_f1 = sum(s["f1"] for s in sas) / n
        avg_ro_p = sum(s["retrieval_only_precision"] for s in sas) / n
        avg_ro_r = sum(s["retrieval_only_recall"] for s in sas) / n
        avg_ro_f1 = sum(s["retrieval_only_f1"] for s in sas) / n
        avg_survival = sum(s["retrieval_survival_rate"] for s in sas) / n

        results[str(top_n)] = {
            "per_sa": top_n_results,
            "avg_precision": round(avg_p, 4),
            "avg_recall": round(avg_r, 4),
            "avg_f1": round(avg_f1, 4),
            "avg_retrieval_only_precision": round(avg_ro_p, 4),
            "avg_retrieval_only_recall": round(avg_ro_r, 4),
            "avg_retrieval_only_f1": round(avg_ro_f1, 4),
            "avg_retrieval_survival_rate": round(avg_survival, 4),
        }

        print(
            f"    AVG: P={avg_p:.3f} R={avg_r:.3f} F1={avg_f1:.3f} "
            f"| retrieval-only: P={avg_ro_p:.3f} R={avg_ro_r:.3f} F1={avg_ro_f1:.3f} "
            f"| survival={avg_survival:.3f}"
        )

    # Select best: prefer best precision where recall >= 0.5
    eligible = {t: r for t, r in results.items() if r["avg_recall"] >= 0.5}
    if eligible:
        best_top_n_str = max(eligible, key=lambda t: eligible[t]["avg_precision"])
        best_top_n = int(best_top_n_str)
        rationale = (
            f"Best precision ({eligible[best_top_n_str]['avg_precision']:.4f}) "
            f"at recall >= 0.5 ({eligible[best_top_n_str]['avg_recall']:.4f})"
        )
    else:
        best_top_n_str = max(results, key=lambda t: results[t]["avg_f1"])
        best_top_n = int(best_top_n_str)
        rationale = (
            f"No top-N achieved recall >= 0.5. Best F1 "
            f"({results[best_top_n_str]['avg_f1']:.4f}) selected."
        )

    print(f"\n  Selected top-N: {best_top_n} — {rationale}")

    return {
        "test": "rag_top_n_calibration",
        "top_n_values": results,
        "selected_top_n": best_top_n,
        "selection_rationale": rationale,
    }


# ============================================================
# Phase 2: Full Benchmark (27 SAs)
# ============================================================


def run_phase2(G, store, client, evaluator, top_n: int) -> dict:
    """Evaluate all 27 SAs with calibrated top-N."""
    from src.evaluation.ground_truth import (
        build_sa_query,
        extract_all_ground_truths,
    )

    print("\n" + "=" * 70)
    print(f"RAG PHASE 2: Full Benchmark (top_n={top_n})")
    print("=" * 70)

    truths = extract_all_ground_truths(G)
    all_sas = sorted(truths.keys())
    print(f"  {len(all_sas)} Standard Approaches to evaluate")

    # Load partial progress
    partial = load_phase("rag_phase2_partial") or {}
    per_sa = partial.get("per_sa", {})
    completed = set(per_sa.keys())
    remaining = [sa for sa in all_sas if sa not in completed]
    if completed:
        print(f"  Resuming: {len(completed)} done, {len(remaining)} remaining")

    total_t0 = time.time()

    for i, sa_title in enumerate(remaining, start=len(completed) + 1):
        query = build_sa_query(sa_title)
        truth = truths[sa_title]

        print(f"  [{i}/{len(all_sas)}] {sa_title[:50]}...", end="", flush=True)

        try:
            output, ev, elapsed = _run_single_sa(
                G, store, client, evaluator, sa_title, query, top_n
            )
        except Exception as e:
            logger.error("Failed on %s: %s", sa_title, e)
            per_sa[sa_title] = {"error": str(e)}
            save_phase("rag_phase2_partial", {"per_sa": per_sa, "top_n": top_n})
            continue

        m = ev.metrics
        rag_metrics = _compute_rag_metrics(output, ev, truth.method_nids)

        per_sa[sa_title] = {
            "precision": m.method_precision,
            "recall": m.method_recall,
            "f1": m.method_f1,
            "method_group_precision": m.method_group_precision,
            "method_group_recall": m.method_group_recall,
            "variant_accuracy": m.variant_accuracy,
            "dependency_completeness": m.dependency_completeness,
            "cross_cutting_recall": m.cross_cutting_recall,
            "correct": m.methods_correct,
            "truth": m.methods_in_truth,
            "result": m.methods_in_result,
            "missing": m.methods_missing,
            "extra": m.methods_extra,
            "elapsed_s": round(elapsed, 1),
            **rag_metrics,
            # Full provenance: nid -> source (enables per-method traceability)
            "provenance": {str(k): v for k, v in output.provenance.items()},
            # Retrieval scores: nid -> similarity score (all Milvus hits)
            "retrieval_hits": {str(k): v for k, v in output.retrieval_hits.items()},
            # Variant decisions made during expansion
            "variant_decisions_detail": output.variant_decisions,
        }

        print(
            f" done ({elapsed:.1f}s) P={m.method_precision:.3f} "
            f"R={m.method_recall:.3f} F1={m.method_f1:.3f} "
            f"({m.methods_correct}/{m.methods_in_truth}) "
            f"hitrate={rag_metrics['retrieval_hit_rate']:.3f} "
            f"RO_F1={rag_metrics['retrieval_only_f1']:.3f}"
        )

        # Save partial progress
        save_phase("rag_phase2_partial", {"per_sa": per_sa, "top_n": top_n})

    total_elapsed = time.time() - total_t0

    # Compute aggregates
    sas_done = [
        m for m in per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
    ]
    n = len(sas_done)

    def avg(key):
        return round(sum(m[key] for m in sas_done) / n, 4) if n else 0

    summary = {
        "sa_count": n,
        "top_n": top_n,
        "averages": {
            "method_precision": avg("precision"),
            "method_recall": avg("recall"),
            "method_f1": avg("f1"),
            "method_group_precision": avg("method_group_precision"),
            "method_group_recall": avg("method_group_recall"),
            "variant_accuracy": avg("variant_accuracy"),
            "dependency_completeness": avg("dependency_completeness"),
            "cross_cutting_recall": avg("cross_cutting_recall"),
            "retrieval_hit_rate": avg("retrieval_hit_rate"),
            "retrieval_only_precision": avg("retrieval_only_precision"),
            "retrieval_only_recall": avg("retrieval_only_recall"),
            "retrieval_only_f1": avg("retrieval_only_f1"),
            "retrieval_survival_rate": avg("retrieval_survival_rate"),
            "llm_calls_made": avg("llm_calls_made"),
        },
    }

    print(f"\n  RAG Benchmark ({n} SAs, top_n={top_n}):")
    for k, v in summary["averages"].items():
        print(f"    {k:30s}: {v:.4f}")

    return {
        "test": "rag_full_benchmark",
        "decider": "rag",
        "top_n": top_n,
        "sa_benchmark": {"summary": summary, "per_sa": per_sa},
        "elapsed_s": round(total_elapsed, 1),
    }


# ============================================================
# Phase 3: HyDE A/B
# ============================================================


def run_phase3(G, store, client, evaluator, top_n: int) -> dict:
    """Compare RAG pipeline with and without HyDE on 5 representative SAs."""
    from src.evaluation.ground_truth import build_sa_query, extract_ground_truth

    print("\n" + "=" * 70)
    print("RAG PHASE 3: HyDE A/B Comparison")
    print("=" * 70)

    results = {}
    for sa_title in REPRESENTATIVE_SAS:
        print(f"\n  SA: {sa_title}")
        query = build_sa_query(sa_title)
        truth = extract_ground_truth(G, sa_title)

        # Without HyDE
        print("    [no HyDE] ...", end="", flush=True)
        output_no, ev_no, t_no = _run_single_sa(
            G, store, client, evaluator, sa_title, query, top_n, use_hyde=False
        )
        print(f" done ({t_no:.1f}s)")

        # With HyDE
        print("    [with HyDE] ...", end="", flush=True)
        output_yes, ev_yes, t_yes = _run_single_sa(
            G, store, client, evaluator, sa_title, query, top_n, use_hyde=True
        )
        print(f" done ({t_yes:.1f}s)")

        m_no = ev_no.metrics
        m_yes = ev_yes.metrics
        rag_no = _compute_rag_metrics(output_no, ev_no, truth.method_nids)
        rag_yes = _compute_rag_metrics(output_yes, ev_yes, truth.method_nids)

        entry = {
            "no_hyde": {
                "precision": m_no.method_precision,
                "recall": m_no.method_recall,
                "f1": m_no.method_f1,
                "retrieval_hit_rate": rag_no["retrieval_hit_rate"],
                "retrieval_only_f1": rag_no["retrieval_only_f1"],
                "retrieval_precision": rag_no["retrieval_precision"],
                "retrieval_recall": rag_no["retrieval_recall"],
                "retrieval_survival_rate": rag_no["retrieval_survival_rate"],
                "method_count": m_no.methods_in_result,
                "elapsed_s": round(t_no, 1),
            },
            "with_hyde": {
                "precision": m_yes.method_precision,
                "recall": m_yes.method_recall,
                "f1": m_yes.method_f1,
                "retrieval_hit_rate": rag_yes["retrieval_hit_rate"],
                "retrieval_only_f1": rag_yes["retrieval_only_f1"],
                "retrieval_precision": rag_yes["retrieval_precision"],
                "retrieval_recall": rag_yes["retrieval_recall"],
                "retrieval_survival_rate": rag_yes["retrieval_survival_rate"],
                "method_count": m_yes.methods_in_result,
                "hyde_query": output_yes.hyde_query,
                "elapsed_s": round(t_yes, 1),
            },
        }

        f1_delta = m_yes.method_f1 - m_no.method_f1
        hitrate_delta = rag_yes["retrieval_hit_rate"] - rag_no["retrieval_hit_rate"]
        ro_f1_delta = rag_yes["retrieval_only_f1"] - rag_no["retrieval_only_f1"]

        print(
            f"    No HyDE:   P={m_no.method_precision:.3f} "
            f"R={m_no.method_recall:.3f} F1={m_no.method_f1:.3f} "
            f"hitrate={rag_no['retrieval_hit_rate']:.3f} "
            f"RO_F1={rag_no['retrieval_only_f1']:.3f}"
        )
        print(
            f"    With HyDE: P={m_yes.method_precision:.3f} "
            f"R={m_yes.method_recall:.3f} F1={m_yes.method_f1:.3f} "
            f"hitrate={rag_yes['retrieval_hit_rate']:.3f} "
            f"RO_F1={rag_yes['retrieval_only_f1']:.3f}"
        )
        print(
            f"    Delta:     F1={f1_delta:+.3f} hitrate={hitrate_delta:+.3f} "
            f"RO_F1={ro_f1_delta:+.3f} "
            f"(+{t_yes - t_no:.0f}s latency)"
        )

        entry["f1_delta"] = round(f1_delta, 4)
        entry["hitrate_delta"] = round(hitrate_delta, 4)
        entry["ro_f1_delta"] = round(ro_f1_delta, 4)
        entry["latency_delta_s"] = round(t_yes - t_no, 1)
        results[sa_title] = entry

    # Aggregates
    avg_f1_delta = sum(r["f1_delta"] for r in results.values()) / len(results)
    avg_hitrate_delta = sum(r["hitrate_delta"] for r in results.values()) / len(results)
    avg_ro_f1_delta = sum(r["ro_f1_delta"] for r in results.values()) / len(results)

    return {
        "test": "rag_hyde_ab",
        "top_n": top_n,
        "sa_count": len(results),
        "avg_f1_delta": round(avg_f1_delta, 4),
        "avg_hitrate_delta": round(avg_hitrate_delta, 4),
        "avg_ro_f1_delta": round(avg_ro_f1_delta, 4),
        "per_sa": results,
    }


# ============================================================
# Phase 4: Comparison Report
# ============================================================


def run_phase4() -> dict:
    """Build comparison report: RAG vs graph-BFS vs accept_all."""
    print("\n" + "=" * 70)
    print("RAG PHASE 4: Comparison Report")
    print("=" * 70)

    rag_data = load_phase("rag_phase2_benchmark")
    bfs_data = load_phase("phase2_llm_benchmark")
    accept_all_data = load_phase("phase1_accept_all")

    if not rag_data:
        print("  ERROR: RAG Phase 2 results not found")
        return {"error": "rag_phase2_benchmark not found"}

    rag_per_sa = rag_data.get("sa_benchmark", {}).get("per_sa", {})
    bfs_per_sa = (bfs_data or {}).get("sa_benchmark", {}).get("per_sa", {})

    # Per-SA comparison table
    comparison = {}
    for sa_title in sorted(rag_per_sa.keys()):
        rag_m = rag_per_sa.get(sa_title, {})
        bfs_m = bfs_per_sa.get(sa_title, {})

        if "error" in rag_m:
            continue

        entry = {
            "rag": {
                "precision": rag_m.get("precision", 0),
                "recall": rag_m.get("recall", 0),
                "f1": rag_m.get("f1", 0),
                "variant_accuracy": rag_m.get("variant_accuracy", 0),
                "dependency_completeness": rag_m.get("dependency_completeness", 0),
                "cross_cutting_recall": rag_m.get("cross_cutting_recall", 0),
                "llm_calls_made": rag_m.get("llm_calls_made", 0),
                "method_count": rag_m.get("result", 0),
                "retrieval_hit_rate": rag_m.get("retrieval_hit_rate", 0),
                "retrieval_only_f1": rag_m.get("retrieval_only_f1", 0),
                "retrieval_survival_rate": rag_m.get("retrieval_survival_rate", 0),
                "scoped_groups": rag_m.get("scoped_groups", []),
            },
        }

        if bfs_m and "error" not in bfs_m:
            entry["bfs"] = {
                "precision": bfs_m.get("precision", 0),
                "recall": bfs_m.get("recall", 0),
                "f1": bfs_m.get("f1", 0),
                "variant_accuracy": bfs_m.get("variant_accuracy", 0),
                "dependency_completeness": bfs_m.get("dependency_completeness", 0),
                "cross_cutting_recall": bfs_m.get("cross_cutting_recall", 0),
                "method_count": bfs_m.get("result", 0),
            }
            entry["f1_delta_vs_bfs"] = round(rag_m.get("f1", 0) - bfs_m.get("f1", 0), 4)
            entry["precision_delta_vs_bfs"] = round(
                rag_m.get("precision", 0) - bfs_m.get("precision", 0), 4
            )

        comparison[sa_title] = entry

    # Aggregate deltas
    n = len(comparison)
    rag_avgs = rag_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})

    bfs_avgs = {}
    if bfs_data:
        bfs_avgs = (
            bfs_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )

    accept_all_avgs = {}
    if accept_all_data:
        accept_all_avgs = (
            accept_all_data.get("sa_benchmark", {})
            .get("summary", {})
            .get("averages", {})
        )

    aggregate = {
        "rag": rag_avgs,
        "bfs": bfs_avgs,
        "accept_all": accept_all_avgs,
    }

    if bfs_avgs:
        aggregate["rag_vs_bfs"] = {
            k: round(rag_avgs.get(k, 0) - bfs_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }

    if accept_all_avgs:
        aggregate["rag_vs_accept_all"] = {
            k: round(rag_avgs.get(k, 0) - accept_all_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }

    # Print summary
    print("\n  RAG averages:")
    for k, v in rag_avgs.items():
        print(f"    {k:30s}: {v:.4f}")

    if bfs_avgs:
        print("\n  BFS averages:")
        for k in ["method_precision", "method_recall", "method_f1"]:
            print(f"    {k:30s}: {bfs_avgs.get(k, 0):.4f}")
        deltas = aggregate.get("rag_vs_bfs", {})
        print("\n  RAG vs BFS deltas:")
        for k, v in deltas.items():
            print(f"    {k:30s}: {v:+.4f}")

    return {
        "test": "rag_comparison",
        "sa_count": n,
        "per_sa": comparison,
        "aggregate": aggregate,
    }


# ============================================================
# Phase 5: Subset Evaluation
# ============================================================


def run_phase5(G, store, client, evaluator, top_n: int) -> dict:
    """Evaluate focused queries (phase, method group, deliverable subsets) on 5 SAs."""
    from src.evaluation.subset_ground_truth import extract_all_subsets
    from src.services.rag_expansion_engine import RAGExpansionEngine

    print("\n" + "=" * 70)
    print(f"RAG PHASE 5: Subset Evaluation (top_n={top_n})")
    print("=" * 70)

    subsets = extract_all_subsets(G, sa_titles=REPRESENTATIVE_SAS)
    print(f"  {len(subsets)} subset test cases extracted")

    results: list[dict] = []

    for i, subset in enumerate(subsets, 1):
        print(
            f"  [{i}/{len(subsets)}] {subset.subset_type}:{subset.subset_name[:30]:30s} "
            f"({subset.sa_title[:30]}) ...",
            end="",
            flush=True,
        )

        truth_nids = subset.method_nids
        if not truth_nids or not subset.query:
            print(" skipped (empty)")
            continue

        try:
            t0 = time.time()
            engine = RAGExpansionEngine(
                G=G,
                content_store=store,
                milvus_client=client,
                top_n=top_n,
                max_completion_hops=3,
                use_hyde=False,
            )
            output = engine.run(subset.query)
            elapsed = time.time() - t0
        except Exception as e:
            logger.error(
                "Failed on subset %s/%s: %s", subset.sa_title, subset.subset_name, e
            )
            results.append(
                {
                    "sa_title": subset.sa_title,
                    "subset_type": subset.subset_type,
                    "subset_name": subset.subset_name,
                    "query": subset.query,
                    "error": str(e),
                }
            )
            continue

        # Evaluate against subset ground truth
        result_nids = {s.nid for s in output.result.steps}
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

        # Retrieval-only baseline for this subset
        rag_metrics = _compute_rag_metrics(output, None, truth_nids)

        entry = {
            "sa_title": subset.sa_title,
            "subset_type": subset.subset_type,
            "subset_name": subset.subset_name,
            "query": subset.query,
            "truth_count": len(truth_nids),
            "result_count": len(result_nids),
            "correct": len(correct),
            "missing": len(missing),
            "extra": len(extra),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "retrieval_only_precision": rag_metrics["retrieval_only_precision"],
            "retrieval_only_recall": rag_metrics["retrieval_only_recall"],
            "retrieval_only_f1": rag_metrics["retrieval_only_f1"],
            "retrieval_hit_rate": rag_metrics["retrieval_hit_rate"],
            "retrieval_survival_rate": rag_metrics["retrieval_survival_rate"],
            "retrieval_sourced": rag_metrics["retrieval_sourced"],
            "graph_added": rag_metrics["graph_added"],
            "scoped_groups": rag_metrics["scoped_groups"],
            "elapsed_s": round(elapsed, 1),
        }

        results.append(entry)

        print(
            f" P={precision:.3f} R={recall:.3f} F1={f1:.3f} "
            f"({len(correct)}/{len(truth_nids)}) "
            f"RO_F1={rag_metrics['retrieval_only_f1']:.3f} "
            f"({elapsed:.1f}s)"
        )

    # Aggregate by subset type
    type_aggs: dict[str, dict] = {}
    for stype in ("phase", "method_group", "deliverable"):
        entries = [
            r for r in results if r.get("subset_type") == stype and "error" not in r
        ]
        if not entries:
            continue
        n = len(entries)
        type_aggs[stype] = {
            "count": n,
            "avg_precision": round(sum(e["precision"] for e in entries) / n, 4),
            "avg_recall": round(sum(e["recall"] for e in entries) / n, 4),
            "avg_f1": round(sum(e["f1"] for e in entries) / n, 4),
            "avg_retrieval_only_f1": round(
                sum(e["retrieval_only_f1"] for e in entries) / n, 4
            ),
        }
        print(
            f"\n  {stype} ({n} cases): "
            f"P={type_aggs[stype]['avg_precision']:.3f} "
            f"R={type_aggs[stype]['avg_recall']:.3f} "
            f"F1={type_aggs[stype]['avg_f1']:.3f} "
            f"RO_F1={type_aggs[stype]['avg_retrieval_only_f1']:.3f}"
        )

    # Overall aggregate
    valid = [r for r in results if "error" not in r]
    n_valid = len(valid)
    overall = {}
    if n_valid:
        overall = {
            "count": n_valid,
            "avg_precision": round(sum(e["precision"] for e in valid) / n_valid, 4),
            "avg_recall": round(sum(e["recall"] for e in valid) / n_valid, 4),
            "avg_f1": round(sum(e["f1"] for e in valid) / n_valid, 4),
            "avg_retrieval_only_f1": round(
                sum(e["retrieval_only_f1"] for e in valid) / n_valid, 4
            ),
        }

    return {
        "test": "rag_subset_evaluation",
        "top_n": top_n,
        "total_subsets": len(subsets),
        "evaluated": n_valid,
        "errors": len(results) - n_valid,
        "by_type": type_aggs,
        "overall": overall,
        "per_subset": results,
    }


# ============================================================
# Phase 6: Titles-Only Baseline
# ============================================================


def _run_single_sa_titles_only(
    G, store, client, evaluator, sa_title, query, top_n, max_hops=3
):
    """Run titles-only pipeline for one SA. Returns (output, eval_response, elapsed)."""
    from src.evaluation.ground_truth import extract_ground_truth
    from src.services.rag_expansion_engine import RAGExpansionEngine

    truth = extract_ground_truth(G, sa_title)

    t0 = time.time()
    engine = RAGExpansionEngine(
        G=G,
        content_store=store,
        milvus_client=client,
        top_n=top_n,
        max_completion_hops=max_hops,
        use_hyde=False,
        skip_retrieval=True,
    )
    output = engine.run(query)
    elapsed = time.time() - t0

    ev = evaluator.evaluate(output.result, truth, "titles_only")
    return output, ev, elapsed


def _compute_title_metrics(output, ev, truth_nids):
    """Compute metrics for title-selection pipeline (mirrors _compute_rag_metrics)."""
    source_nids: dict[str, set[int]] = {}
    for nid, source in output.provenance.items():
        source_nids.setdefault(source, set()).add(nid)

    title_nids = source_nids.get("title_selection", set())

    # Title-selection-only baseline (isolates LLM title selection)
    title_correct = title_nids & truth_nids
    title_only_precision = len(title_correct) / len(title_nids) if title_nids else 0.0
    title_only_recall = len(title_correct) / len(truth_nids) if truth_nids else 0.0
    title_only_f1 = (
        2
        * title_only_precision
        * title_only_recall
        / (title_only_precision + title_only_recall)
        if (title_only_precision + title_only_recall) > 0
        else 0.0
    )

    # Stratified correct/extra by provenance source
    source_types = [
        "title_selection",
        "graph_completion",
        "mandatory",
        "variant_resolution",
        "shared_deliverable",
    ]
    stratified_correct: dict[str, int] = {}
    stratified_extra: dict[str, int] = {}
    for src in source_types:
        nids = source_nids.get(src, set())
        stratified_correct[src] = len(nids & truth_nids)
        stratified_extra[src] = len(nids - truth_nids)

    return {
        "title_only_precision": round(title_only_precision, 4),
        "title_only_recall": round(title_only_recall, 4),
        "title_only_f1": round(title_only_f1, 4),
        "title_sourced": len(title_nids),
        "graph_added": len(source_nids.get("graph_completion", set())),
        "mandatory_added": len(source_nids.get("mandatory", set())),
        "variant_resolution_added": len(source_nids.get("variant_resolution", set())),
        "shared_deliverable_added": len(source_nids.get("shared_deliverable", set())),
        "llm_calls_made": output.llm_calls_made,
        "scoped_groups": output.scoped_groups,
        "stratified_correct": stratified_correct,
        "stratified_extra": stratified_extra,
    }


def run_phase6(G, store, client, evaluator, top_n: int) -> dict:
    """Titles-only baseline: LLM selects from method titles, no Milvus retrieval."""
    from src.evaluation.ground_truth import (
        build_sa_query,
        extract_all_ground_truths,
    )

    print("\n" + "=" * 70)
    print(f"RAG PHASE 6: Titles-Only Baseline (top_n={top_n})")
    print("=" * 70)

    truths = extract_all_ground_truths(G)
    all_sas = sorted(truths.keys())
    print(f"  {len(all_sas)} Standard Approaches to evaluate")

    # Load partial progress
    partial = load_phase("rag_phase6_partial") or {}
    per_sa = partial.get("per_sa", {})
    completed = set(per_sa.keys())
    remaining = [sa for sa in all_sas if sa not in completed]
    if completed:
        print(f"  Resuming: {len(completed)} done, {len(remaining)} remaining")

    total_t0 = time.time()

    for i, sa_title in enumerate(remaining, start=len(completed) + 1):
        query = build_sa_query(sa_title)
        truth = truths[sa_title]

        print(f"  [{i}/{len(all_sas)}] {sa_title[:50]}...", end="", flush=True)

        try:
            output, ev, elapsed = _run_single_sa_titles_only(
                G, store, client, evaluator, sa_title, query, top_n
            )
        except Exception as e:
            logger.error("Failed on %s: %s", sa_title, e)
            per_sa[sa_title] = {"error": str(e)}
            save_phase("rag_phase6_partial", {"per_sa": per_sa, "top_n": top_n})
            continue

        m = ev.metrics
        title_metrics = _compute_title_metrics(output, ev, truth.method_nids)

        per_sa[sa_title] = {
            "precision": m.method_precision,
            "recall": m.method_recall,
            "f1": m.method_f1,
            "method_group_precision": m.method_group_precision,
            "method_group_recall": m.method_group_recall,
            "variant_accuracy": m.variant_accuracy,
            "dependency_completeness": m.dependency_completeness,
            "cross_cutting_recall": m.cross_cutting_recall,
            "correct": m.methods_correct,
            "truth": m.methods_in_truth,
            "result": m.methods_in_result,
            "missing": m.methods_missing,
            "extra": m.methods_extra,
            "elapsed_s": round(elapsed, 1),
            **title_metrics,
            "provenance": {str(k): v for k, v in output.provenance.items()},
            "variant_decisions_detail": output.variant_decisions,
        }

        print(
            f" done ({elapsed:.1f}s) P={m.method_precision:.3f} "
            f"R={m.method_recall:.3f} F1={m.method_f1:.3f} "
            f"({m.methods_correct}/{m.methods_in_truth}) "
            f"TO_F1={title_metrics['title_only_f1']:.3f}"
        )

        save_phase("rag_phase6_partial", {"per_sa": per_sa, "top_n": top_n})

    total_elapsed = time.time() - total_t0

    # Compute aggregates
    sas_done = [
        m for m in per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
    ]
    n = len(sas_done)

    def avg(key):
        return round(sum(m[key] for m in sas_done) / n, 4) if n else 0

    summary = {
        "sa_count": n,
        "top_n": top_n,
        "averages": {
            "method_precision": avg("precision"),
            "method_recall": avg("recall"),
            "method_f1": avg("f1"),
            "method_group_precision": avg("method_group_precision"),
            "method_group_recall": avg("method_group_recall"),
            "variant_accuracy": avg("variant_accuracy"),
            "dependency_completeness": avg("dependency_completeness"),
            "cross_cutting_recall": avg("cross_cutting_recall"),
            "title_only_precision": avg("title_only_precision"),
            "title_only_recall": avg("title_only_recall"),
            "title_only_f1": avg("title_only_f1"),
            "llm_calls_made": avg("llm_calls_made"),
        },
    }

    print(f"\n  Titles-Only Benchmark ({n} SAs, top_n={top_n}):")
    for k, v in summary["averages"].items():
        print(f"    {k:30s}: {v:.4f}")

    # Load RAG Phase 2 for comparison
    rag_data = load_phase("rag_phase2_benchmark")
    comparison = {}
    if rag_data:
        rag_avgs = (
            rag_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        rag_per_sa = rag_data.get("sa_benchmark", {}).get("per_sa", {})
        comparison["rag_averages"] = rag_avgs
        comparison["deltas"] = {
            k: round(summary["averages"].get(k, 0) - rag_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }

        # Per-SA seed overlap
        seed_overlaps = {}
        for sa_title in per_sa:
            if "error" in per_sa[sa_title] or sa_title not in rag_per_sa:
                continue
            if "error" in rag_per_sa.get(sa_title, {}):
                continue

            title_prov = per_sa[sa_title].get("provenance", {})
            rag_prov = rag_per_sa[sa_title].get("provenance", {})

            title_seeds = {
                int(k) for k, v in title_prov.items() if v == "title_selection"
            }
            rag_seeds = {int(k) for k, v in rag_prov.items() if v == "retrieval"}
            overlap = title_seeds & rag_seeds

            seed_overlaps[sa_title] = {
                "title_seeds": len(title_seeds),
                "rag_seeds": len(rag_seeds),
                "overlap": len(overlap),
                "jaccard": round(len(overlap) / len(title_seeds | rag_seeds), 4)
                if (title_seeds | rag_seeds)
                else 0.0,
            }
        comparison["seed_overlaps"] = seed_overlaps

        if seed_overlaps:
            avg_jaccard = sum(v["jaccard"] for v in seed_overlaps.values()) / len(
                seed_overlaps
            )
            comparison["avg_seed_jaccard"] = round(avg_jaccard, 4)
            print(f"\n  Avg seed overlap (Jaccard) with RAG: {avg_jaccard:.4f}")

        print("\n  Titles-Only vs RAG deltas:")
        for k, v in comparison["deltas"].items():
            print(f"    {k:30s}: {v:+.4f}")

    return {
        "test": "rag_titles_only_baseline",
        "decider": "titles_only",
        "top_n": top_n,
        "sa_benchmark": {"summary": summary, "per_sa": per_sa},
        "comparison_with_rag": comparison,
        "elapsed_s": round(total_elapsed, 1),
    }


# ============================================================
# Phase 7: Max-Hops Sweep
# ============================================================


def run_phase7(G, store, client, evaluator, top_n: int) -> dict:
    """Sweep max_completion_hops (1, 2) to find precision/recall tradeoff."""
    from src.evaluation.ground_truth import (
        build_sa_query,
        extract_all_ground_truths,
    )

    HOPS_TO_TEST = [1, 2]

    print("\n" + "=" * 70)
    print(f"RAG PHASE 7: Max-Hops Sweep (top_n={top_n})")
    print("=" * 70)

    truths = extract_all_ground_truths(G)
    all_sas = sorted(truths.keys())
    print(
        f"  {len(all_sas)} SAs x {len(HOPS_TO_TEST)} hop values = "
        f"{len(all_sas) * len(HOPS_TO_TEST)} runs"
    )

    total_t0 = time.time()
    results_by_hops: dict[int, dict] = {}

    for max_hops in HOPS_TO_TEST:
        print(f"\n  --- max_hops={max_hops} ---")
        per_sa: dict[str, dict] = {}

        for i, sa_title in enumerate(all_sas, 1):
            query = build_sa_query(sa_title)
            truth = truths[sa_title]

            print(
                f"    [{i}/{len(all_sas)}] {sa_title[:45]}...",
                end="",
                flush=True,
            )

            try:
                output, ev, elapsed = _run_single_sa(
                    G,
                    store,
                    client,
                    evaluator,
                    sa_title,
                    query,
                    top_n,
                    max_hops=max_hops,
                )
            except Exception as e:
                logger.error("Failed on %s (hops=%d): %s", sa_title, max_hops, e)
                per_sa[sa_title] = {"error": str(e)}
                continue

            m = ev.metrics
            rag_metrics = _compute_rag_metrics(output, ev, truth.method_nids)

            per_sa[sa_title] = {
                "precision": m.method_precision,
                "recall": m.method_recall,
                "f1": m.method_f1,
                "variant_accuracy": m.variant_accuracy,
                "dependency_completeness": m.dependency_completeness,
                "cross_cutting_recall": m.cross_cutting_recall,
                "correct": m.methods_correct,
                "truth": m.methods_in_truth,
                "result": m.methods_in_result,
                "elapsed_s": round(elapsed, 1),
                "retrieval_only_precision": rag_metrics["retrieval_only_precision"],
                "retrieval_only_recall": rag_metrics["retrieval_only_recall"],
                "retrieval_only_f1": rag_metrics["retrieval_only_f1"],
                "retrieval_hit_rate": rag_metrics["retrieval_hit_rate"],
                "retrieval_sourced": rag_metrics["retrieval_sourced"],
                "graph_added": rag_metrics["graph_added"],
            }

            print(
                f" P={m.method_precision:.3f} R={m.method_recall:.3f} "
                f"F1={m.method_f1:.3f} ({m.methods_in_result} methods) "
                f"({elapsed:.1f}s)"
            )

        # Aggregate for this hop count
        sas_done = [
            m for m in per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
        ]
        n = len(sas_done)

        def avg(key):
            return round(sum(m[key] for m in sas_done) / n, 4) if n else 0

        summary = {
            "sa_count": n,
            "max_hops": max_hops,
            "averages": {
                "method_precision": avg("precision"),
                "method_recall": avg("recall"),
                "method_f1": avg("f1"),
                "variant_accuracy": avg("variant_accuracy"),
                "dependency_completeness": avg("dependency_completeness"),
                "cross_cutting_recall": avg("cross_cutting_recall"),
                "avg_method_count": round(sum(m["result"] for m in sas_done) / n, 1)
                if n
                else 0,
                "retrieval_only_precision": avg("retrieval_only_precision"),
                "retrieval_only_recall": avg("retrieval_only_recall"),
                "retrieval_only_f1": avg("retrieval_only_f1"),
            },
        }

        results_by_hops[max_hops] = {"summary": summary, "per_sa": per_sa}

        print(
            f"\n    hops={max_hops}: P={summary['averages']['method_precision']:.3f} "
            f"R={summary['averages']['method_recall']:.3f} "
            f"F1={summary['averages']['method_f1']:.3f} "
            f"({summary['averages']['avg_method_count']:.0f} methods avg)"
        )

    total_elapsed = time.time() - total_t0

    # Include hops=3 from Phase 2 for comparison
    rag_data = load_phase("rag_phase2_benchmark")
    hops3_summary = None
    if rag_data:
        rag_avgs = (
            rag_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        rag_per_sa = rag_data.get("sa_benchmark", {}).get("per_sa", {})
        sas_done_3 = [
            m for m in rag_per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
        ]
        n3 = len(sas_done_3)
        hops3_summary = {
            "sa_count": n3,
            "max_hops": 3,
            "averages": {
                "method_precision": rag_avgs.get("method_precision", 0),
                "method_recall": rag_avgs.get("method_recall", 0),
                "method_f1": rag_avgs.get("method_f1", 0),
                "variant_accuracy": rag_avgs.get("variant_accuracy", 0),
                "dependency_completeness": rag_avgs.get("dependency_completeness", 0),
                "cross_cutting_recall": rag_avgs.get("cross_cutting_recall", 0),
                "avg_method_count": round(
                    sum(m.get("result", 0) for m in sas_done_3) / n3, 1
                )
                if n3
                else 0,
                "retrieval_only_precision": rag_avgs.get("retrieval_only_precision", 0),
                "retrieval_only_recall": rag_avgs.get("retrieval_only_recall", 0),
                "retrieval_only_f1": rag_avgs.get("retrieval_only_f1", 0),
            },
        }

    # Print comparison table
    print("\n  === Hops Sweep Summary ===")
    print(
        f"  {'Hops':>4s}  {'P':>6s}  {'R':>6s}  {'F1':>6s}  {'Methods':>8s}  "
        f"{'RO P':>6s}  {'RO R':>6s}  {'RO F1':>6s}"
    )
    for hops in HOPS_TO_TEST:
        a = results_by_hops[hops]["summary"]["averages"]
        print(
            f"  {hops:>4d}  {a['method_precision']:>6.3f}  {a['method_recall']:>6.3f}  "
            f"{a['method_f1']:>6.3f}  {a['avg_method_count']:>8.0f}  "
            f"{a['retrieval_only_precision']:>6.3f}  {a['retrieval_only_recall']:>6.3f}  "
            f"{a['retrieval_only_f1']:>6.3f}"
        )
    if hops3_summary:
        a = hops3_summary["averages"]
        print(
            f"  {3:>4d}  {a['method_precision']:>6.3f}  {a['method_recall']:>6.3f}  "
            f"{a['method_f1']:>6.3f}  {a['avg_method_count']:>8.0f}  "
            f"{a['retrieval_only_precision']:>6.3f}  {a['retrieval_only_recall']:>6.3f}  "
            f"{a['retrieval_only_f1']:>6.3f}"
        )

    return {
        "test": "rag_hops_sweep",
        "top_n": top_n,
        "hops_tested": HOPS_TO_TEST,
        "results_by_hops": {str(h): results_by_hops[h] for h in HOPS_TO_TEST},
        "hops_3_from_phase2": hops3_summary,
        "elapsed_s": round(total_elapsed, 1),
    }


# ============================================================
# Phase 8: Retrieval-Enriched Expansion
# ============================================================


def _p8_score_stats(vals: list[float]) -> dict:
    """Compute summary statistics for a list of retrieval scores."""
    import statistics as st

    if not vals:
        return {"count": 0, "mean": 0.0, "median": 0.0, "nonzero": 0}
    return {
        "count": len(vals),
        "mean": round(st.mean(vals), 4),
        "median": round(st.median(vals), 4),
        "nonzero": sum(1 for v in vals if v > 0),
    }


def run_phase8(G, store, client, evaluator) -> dict:
    """Retrieval-enriched expansion: ExpansionEngine + RetrievalEnrichedDecider.

    Runs all 27 SAs through the full expansion pipeline with retrieval scores
    informing every decision point. This tests whether feeding Milvus retrieval
    scores into every LLM decision (not just seeding) improves method selection.
    """
    from src.evaluation.ground_truth import (
        build_sa_query,
        extract_all_ground_truths,
    )
    from src.services.decision_functions import LLMDecider
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import get_all_method_groups
    from src.services.retrieval_enriched_decider import RetrievalEnrichedDecider

    print("\n" + "=" * 70)
    print("RAG PHASE 8: Retrieval-Enriched Expansion")
    print("=" * 70)

    truths = extract_all_ground_truths(G)
    all_sas = sorted(truths.keys())
    all_groups = get_all_method_groups(G)
    print(f"  {len(all_sas)} Standard Approaches to evaluate")

    # Load partial progress
    partial = load_phase("rag_phase8_partial") or {}
    per_sa = partial.get("per_sa", {})
    completed = set(per_sa.keys())
    remaining = [sa for sa in all_sas if sa not in completed]
    if completed:
        print(f"  Resuming: {len(completed)} done, {len(remaining)} remaining")

    total_t0 = time.time()

    for i, sa_title in enumerate(remaining, start=len(completed) + 1):
        query = build_sa_query(sa_title)
        truth = truths[sa_title]

        print(f"  [{i}/{len(all_sas)}] {sa_title[:50]}...", end="", flush=True)

        try:
            t0 = time.time()

            # Phase 1: Group scoping (reuse LLMDecider for this step)
            group_scoper = LLMDecider(use_descriptions=True)
            scoped_groups = group_scoper.scope_method_groups(query, all_groups)
            group_scoping_stats = group_scoper.stats

            # Create retrieval-enriched decider with scoped groups
            decider = RetrievalEnrichedDecider(
                milvus_client=client,
                content_store=store,
                query=query,
                scoped_groups=scoped_groups,
                graph=G,
            )

            # Run expansion engine
            engine = ExpansionEngine(G, store, decider)
            result = engine.run(query, scoped_groups)
            elapsed = time.time() - t0

            # Evaluate against ground truth
            ev = evaluator.evaluate(result, truth, "retrieval_enriched")
            m = ev.metrics

            # Compute retrieval score analysis for TP vs FP
            result_nids = {s.nid for s in result.steps}
            truth_nids = truth.method_nids
            tp_nids = result_nids & truth_nids
            fp_nids = result_nids - truth_nids
            fn_nids = truth_nids - result_nids

            scores = decider.retrieval_scores
            tp_scores = [scores.get(nid, 0.0) for nid in tp_nids]
            fp_scores = [scores.get(nid, 0.0) for nid in fp_nids]
            fn_scores = [scores.get(nid, 0.0) for nid in fn_nids]

            per_sa[sa_title] = {
                "precision": m.method_precision,
                "recall": m.method_recall,
                "f1": m.method_f1,
                "method_group_precision": m.method_group_precision,
                "method_group_recall": m.method_group_recall,
                "variant_accuracy": m.variant_accuracy,
                "dependency_completeness": m.dependency_completeness,
                "cross_cutting_recall": m.cross_cutting_recall,
                "correct": m.methods_correct,
                "truth": m.methods_in_truth,
                "result": m.methods_in_result,
                "missing": m.methods_missing,
                "extra": m.methods_extra,
                "elapsed_s": round(elapsed, 1),
                "scoped_groups": scoped_groups,
                "group_scoping_stats": group_scoping_stats,
                "decider_stats": decider.stats,
                "expansion_stats": result.stats,
                "retrieval_score_analysis": {
                    "tp": _p8_score_stats(tp_scores),
                    "fp": _p8_score_stats(fp_scores),
                    "fn": _p8_score_stats(fn_scores),
                },
            }

            print(
                f" done ({elapsed:.1f}s) P={m.method_precision:.3f} "
                f"R={m.method_recall:.3f} F1={m.method_f1:.3f} "
                f"({m.methods_correct}/{m.methods_in_truth}) "
                f"[{m.methods_in_result} methods]"
            )

        except Exception as e:
            logger.error("Failed on %s: %s", sa_title, e, exc_info=True)
            per_sa[sa_title] = {"error": str(e)}
            print(f" ERROR: {e}")

        save_phase("rag_phase8_partial", {"per_sa": per_sa})

    total_elapsed = time.time() - total_t0

    # Compute aggregates
    sas_done = [
        m for m in per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
    ]
    n = len(sas_done)

    def avg(key):
        return round(sum(m[key] for m in sas_done) / n, 4) if n else 0

    summary = {
        "sa_count": n,
        "averages": {
            "method_precision": avg("precision"),
            "method_recall": avg("recall"),
            "method_f1": avg("f1"),
            "method_group_precision": avg("method_group_precision"),
            "method_group_recall": avg("method_group_recall"),
            "variant_accuracy": avg("variant_accuracy"),
            "dependency_completeness": avg("dependency_completeness"),
            "cross_cutting_recall": avg("cross_cutting_recall"),
            "avg_method_count": round(sum(m["result"] for m in sas_done) / n, 1)
            if n
            else 0,
        },
    }

    # Aggregate retrieval score analysis — weighted by count, not mean-of-means
    total_tp_sum = 0.0
    total_tp_count = 0
    total_fp_sum = 0.0
    total_fp_count = 0
    total_fn_sum = 0.0
    total_fn_count = 0
    for m in sas_done:
        rsa = m.get("retrieval_score_analysis", {})
        for category, sum_ref, count_ref in [
            ("tp", "tp_sum", "tp_count"),
            ("fp", "fp_sum", "fp_count"),
            ("fn", "fn_sum", "fn_count"),
        ]:
            info = rsa.get(category, {})
            cnt = info.get("count", 0)
            mean_val = info.get("mean", 0.0)
            if category == "tp":
                total_tp_sum += mean_val * cnt
                total_tp_count += cnt
            elif category == "fp":
                total_fp_sum += mean_val * cnt
                total_fp_count += cnt
            else:
                total_fn_sum += mean_val * cnt
                total_fn_count += cnt

    summary["retrieval_score_analysis"] = {
        "weighted_tp_mean_score": round(total_tp_sum / total_tp_count, 4)
        if total_tp_count
        else 0.0,
        "weighted_fp_mean_score": round(total_fp_sum / total_fp_count, 4)
        if total_fp_count
        else 0.0,
        "weighted_fn_mean_score": round(total_fn_sum / total_fn_count, 4)
        if total_fn_count
        else 0.0,
        "total_tp_count": total_tp_count,
        "total_fp_count": total_fp_count,
        "total_fn_count": total_fn_count,
    }

    # Aggregate decider stats
    total_llm_calls = sum(
        m.get("decider_stats", {}).get("llm_calls", 0)
        + m.get("group_scoping_stats", {}).get("llm_calls", 0)
        for m in sas_done
    )
    summary["avg_llm_calls"] = round(total_llm_calls / n, 1) if n else 0

    print(f"\n  Phase 8 Benchmark ({n} SAs):")
    for k, v in summary["averages"].items():
        print(f"    {k:30s}: {v:.4f}" if isinstance(v, float) else f"    {k:30s}: {v}")
    print(f"    {'avg_llm_calls':30s}: {summary['avg_llm_calls']:.1f}")

    rsa = summary["retrieval_score_analysis"]
    print("\n  Retrieval score analysis (TP vs FP vs FN, weighted):")
    print(
        f"    TP mean score: {rsa['weighted_tp_mean_score']:.4f} (n={rsa['total_tp_count']})"
    )
    print(
        f"    FP mean score: {rsa['weighted_fp_mean_score']:.4f} (n={rsa['total_fp_count']})"
    )
    print(
        f"    FN mean score: {rsa['weighted_fn_mean_score']:.4f} (n={rsa['total_fn_count']})"
    )

    # Load prior phases for comparison
    comparison = {}
    phase2_data = load_phase("rag_phase2_benchmark")
    phase6_data = load_phase("rag_phase6_titles_only")

    if phase2_data:
        rag_avgs = (
            phase2_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        comparison["vs_rag"] = {
            k: round(summary["averages"].get(k, 0) - rag_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }
        print("\n  Phase 8 vs RAG (Phase 2):")
        for k, v in comparison["vs_rag"].items():
            print(f"    {k:30s}: {v:+.4f}")

    if phase6_data:
        p6_avgs = (
            phase6_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        comparison["vs_titles_only"] = {
            k: round(summary["averages"].get(k, 0) - p6_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }
        print("\n  Phase 8 vs Titles-Only (Phase 6):")
        for k, v in comparison["vs_titles_only"].items():
            print(f"    {k:30s}: {v:+.4f}")

    # Load BFS data for comparison
    bfs_data = load_phase("rag_phase4_comparison")
    if bfs_data:
        bfs_avgs = bfs_data.get("aggregate", {}).get("bfs", {})
        if bfs_avgs:
            comparison["vs_bfs"] = {
                k: round(summary["averages"].get(k, 0) - bfs_avgs.get(k, 0), 4)
                for k in ["method_precision", "method_recall", "method_f1"]
                if k in bfs_avgs
            }
            if comparison["vs_bfs"]:
                print("\n  Phase 8 vs Graph-BFS (Phase 4):")
                for k, v in comparison["vs_bfs"].items():
                    print(f"    {k:30s}: {v:+.4f}")

    return {
        "test": "rag_retrieval_enriched_expansion",
        "decider": "retrieval_enriched",
        "sa_benchmark": {"summary": summary, "per_sa": per_sa},
        "comparison": comparison,
        "elapsed_s": round(total_elapsed, 1),
    }


def run_phase9(G, store, client, evaluator) -> dict:
    """Calibrated expansion: statistics-based budgets + hard caps.

    Fixes three compounding problems from Phase 8:
    1. Group scoping too narrow — recall-biased prompt with inclusion rates
    2. Per-group budgets inflated — uses cross-SA median/p75 priors
    3. Root acceptance cascades — hard caps on roots per group + total plan budget
    """
    from src.evaluation.ground_truth import (
        build_sa_query,
        extract_all_ground_truths,
    )
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import get_all_method_groups
    from src.services.retrieval_enriched_decider import CalibratedDecider

    print("\n" + "=" * 70)
    print("RAG PHASE 9: Calibrated Expansion")
    print("=" * 70)

    truths = extract_all_ground_truths(G)
    all_sas = sorted(truths.keys())
    all_groups = get_all_method_groups(G)
    print(f"  {len(all_sas)} Standard Approaches to evaluate")

    # Load partial progress
    partial = load_phase("rag_phase9_partial") or {}
    per_sa = partial.get("per_sa", {})
    completed = set(per_sa.keys())
    remaining = [sa for sa in all_sas if sa not in completed]
    if completed:
        print(f"  Resuming: {len(completed)} done, {len(remaining)} remaining")

    total_t0 = time.time()

    for i, sa_title in enumerate(remaining, start=len(completed) + 1):
        query = build_sa_query(sa_title)
        truth = truths[sa_title]

        print(f"  [{i}/{len(all_sas)}] {sa_title[:50]}...", end="", flush=True)

        try:
            t0 = time.time()

            # Phase 1: Group scoping via CalibratedDecider (recall-biased)
            # Create a temporary decider just for scoping (needs priors but not scores)
            scoping_decider = CalibratedDecider(
                milvus_client=client,
                content_store=store,
                query=query,
                scoped_groups=[],  # No groups yet — just need priors for scoping
                graph=G,
            )
            scoped_groups = scoping_decider.scope_method_groups(query, all_groups)
            group_scoping_stats = scoping_decider.stats

            # Create full decider with scoped groups
            decider = CalibratedDecider(
                milvus_client=client,
                content_store=store,
                query=query,
                scoped_groups=scoped_groups,
                graph=G,
            )

            # Run expansion engine
            engine = ExpansionEngine(G, store, decider)
            result = engine.run(query, scoped_groups)
            elapsed = time.time() - t0

            # Evaluate against ground truth
            ev = evaluator.evaluate(result, truth, "calibrated")
            m = ev.metrics

            # Compute retrieval score analysis for TP vs FP vs FN
            result_nids = {s.nid for s in result.steps}
            truth_nids = truth.method_nids
            tp_nids = result_nids & truth_nids
            fp_nids = result_nids - truth_nids
            fn_nids = truth_nids - result_nids

            scores = decider.retrieval_scores
            tp_scores = [scores.get(nid, 0.0) for nid in tp_nids]
            fp_scores = [scores.get(nid, 0.0) for nid in fp_nids]
            fn_scores = [scores.get(nid, 0.0) for nid in fn_nids]

            # Budget utilization per group
            budget_util = {}
            for grp, budget in decider.stats.get("group_budgets", {}).items():
                count = decider.stats.get("group_method_counts", {}).get(grp, 0)
                budget_util[grp] = {
                    "count": count,
                    "budget": budget,
                    "utilization": round(count / budget, 2) if budget > 0 else 0.0,
                }

            per_sa[sa_title] = {
                "precision": m.method_precision,
                "recall": m.method_recall,
                "f1": m.method_f1,
                "method_group_precision": m.method_group_precision,
                "method_group_recall": m.method_group_recall,
                "variant_accuracy": m.variant_accuracy,
                "dependency_completeness": m.dependency_completeness,
                "cross_cutting_recall": m.cross_cutting_recall,
                "correct": m.methods_correct,
                "truth": m.methods_in_truth,
                "result": m.methods_in_result,
                "missing": m.methods_missing,
                "extra": m.methods_extra,
                "elapsed_s": round(elapsed, 1),
                "scoped_groups": scoped_groups,
                "group_scoping_stats": group_scoping_stats,
                "decider_stats": decider.stats,
                "expansion_stats": result.stats,
                "group_budgets": dict(decider.stats.get("group_budgets", {})),
                "root_budgets": dict(decider.stats.get("root_budgets", {})),
                "group_method_counts": dict(
                    decider.stats.get("group_method_counts", {})
                ),
                "budget_capped_decisions": decider.stats.get(
                    "budget_capped_decisions", 0
                ),
                "budget_utilization": budget_util,
                "retrieval_score_analysis": {
                    "tp": _p8_score_stats(tp_scores),
                    "fp": _p8_score_stats(fp_scores),
                    "fn": _p8_score_stats(fn_scores),
                },
            }

            print(
                f" done ({elapsed:.1f}s) P={m.method_precision:.3f} "
                f"R={m.method_recall:.3f} F1={m.method_f1:.3f} "
                f"({m.methods_correct}/{m.methods_in_truth}) "
                f"[{m.methods_in_result} methods, "
                f"budget_capped={decider.stats.get('budget_capped_decisions', 0)}]"
            )

        except Exception as e:
            logger.error("Failed on %s: %s", sa_title, e, exc_info=True)
            per_sa[sa_title] = {"error": str(e)}
            print(f" ERROR: {e}")

        save_phase("rag_phase9_partial", {"per_sa": per_sa})

    total_elapsed = time.time() - total_t0

    # Compute aggregates
    sas_done = [
        m for m in per_sa.values() if m.get("truth", 0) > 0 and "error" not in m
    ]
    n = len(sas_done)

    def avg(key):
        return round(sum(m[key] for m in sas_done) / n, 4) if n else 0

    summary = {
        "sa_count": n,
        "averages": {
            "method_precision": avg("precision"),
            "method_recall": avg("recall"),
            "method_f1": avg("f1"),
            "method_group_precision": avg("method_group_precision"),
            "method_group_recall": avg("method_group_recall"),
            "variant_accuracy": avg("variant_accuracy"),
            "dependency_completeness": avg("dependency_completeness"),
            "cross_cutting_recall": avg("cross_cutting_recall"),
            "avg_method_count": round(sum(m["result"] for m in sas_done) / n, 1)
            if n
            else 0,
        },
    }

    # Aggregate retrieval score analysis
    total_tp_sum = 0.0
    total_tp_count = 0
    total_fp_sum = 0.0
    total_fp_count = 0
    total_fn_sum = 0.0
    total_fn_count = 0
    for m in sas_done:
        rsa = m.get("retrieval_score_analysis", {})
        for category in ("tp", "fp", "fn"):
            info = rsa.get(category, {})
            cnt = info.get("count", 0)
            mean_val = info.get("mean", 0.0)
            if category == "tp":
                total_tp_sum += mean_val * cnt
                total_tp_count += cnt
            elif category == "fp":
                total_fp_sum += mean_val * cnt
                total_fp_count += cnt
            else:
                total_fn_sum += mean_val * cnt
                total_fn_count += cnt

    summary["retrieval_score_analysis"] = {
        "weighted_tp_mean_score": round(total_tp_sum / total_tp_count, 4)
        if total_tp_count
        else 0.0,
        "weighted_fp_mean_score": round(total_fp_sum / total_fp_count, 4)
        if total_fp_count
        else 0.0,
        "weighted_fn_mean_score": round(total_fn_sum / total_fn_count, 4)
        if total_fn_count
        else 0.0,
        "total_tp_count": total_tp_count,
        "total_fp_count": total_fp_count,
        "total_fn_count": total_fn_count,
    }

    # Aggregate budget stats
    total_budget_capped = sum(
        m.get("budget_capped_decisions", 0) for m in sas_done
    )
    total_llm_calls = sum(
        m.get("decider_stats", {}).get("llm_calls", 0)
        + m.get("group_scoping_stats", {}).get("llm_calls", 0)
        for m in sas_done
    )
    summary["avg_llm_calls"] = round(total_llm_calls / n, 1) if n else 0
    summary["avg_budget_capped"] = round(total_budget_capped / n, 1) if n else 0
    summary["avg_groups_scoped"] = (
        round(sum(len(m.get("scoped_groups", [])) for m in sas_done) / n, 1) if n else 0
    )
    summary["avg_roots_accepted"] = (
        round(
            sum(
                m.get("decider_stats", {}).get("roots_accepted", 0) for m in sas_done
            )
            / n,
            1,
        )
        if n
        else 0
    )

    print(f"\n  Phase 9 Benchmark ({n} SAs):")
    for k, v in summary["averages"].items():
        print(f"    {k:30s}: {v:.4f}" if isinstance(v, float) else f"    {k:30s}: {v}")
    print(f"    {'avg_llm_calls':30s}: {summary['avg_llm_calls']:.1f}")
    print(f"    {'avg_budget_capped':30s}: {summary['avg_budget_capped']:.1f}")
    print(f"    {'avg_groups_scoped':30s}: {summary['avg_groups_scoped']:.1f}")
    print(f"    {'avg_roots_accepted':30s}: {summary['avg_roots_accepted']:.1f}")

    rsa = summary["retrieval_score_analysis"]
    print("\n  Retrieval score analysis (TP vs FP vs FN, weighted):")
    print(
        f"    TP mean score: {rsa['weighted_tp_mean_score']:.4f} (n={rsa['total_tp_count']})"
    )
    print(
        f"    FP mean score: {rsa['weighted_fp_mean_score']:.4f} (n={rsa['total_fp_count']})"
    )
    print(
        f"    FN mean score: {rsa['weighted_fn_mean_score']:.4f} (n={rsa['total_fn_count']})"
    )

    # Load Phase 8 for comparison
    comparison = {}
    phase8_data = load_phase("rag_phase8_retrieval_enriched")
    if phase8_data:
        p8_avgs = (
            phase8_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        comparison["vs_phase8"] = {
            k: round(summary["averages"].get(k, 0) - p8_avgs.get(k, 0), 4)
            for k in [
                "method_precision",
                "method_recall",
                "method_f1",
                "method_group_recall",
            ]
        }
        p8_method_count = p8_avgs.get("avg_method_count", 0)
        comparison["vs_phase8"]["avg_method_count_delta"] = round(
            summary["averages"].get("avg_method_count", 0) - p8_method_count, 1
        )
        print("\n  Phase 9 vs Phase 8:")
        for k, v in comparison["vs_phase8"].items():
            print(f"    {k:30s}: {v:+.4f}" if isinstance(v, float) else f"    {k:30s}: {v:+.1f}")

    # Load Phase 2 and 6 for broader comparison
    phase2_data = load_phase("rag_phase2_benchmark")
    if phase2_data:
        rag_avgs = (
            phase2_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        comparison["vs_rag"] = {
            k: round(summary["averages"].get(k, 0) - rag_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }
        print("\n  Phase 9 vs RAG (Phase 2):")
        for k, v in comparison["vs_rag"].items():
            print(f"    {k:30s}: {v:+.4f}")

    phase6_data = load_phase("rag_phase6_titles_only")
    if phase6_data:
        p6_avgs = (
            phase6_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        comparison["vs_titles_only"] = {
            k: round(summary["averages"].get(k, 0) - p6_avgs.get(k, 0), 4)
            for k in ["method_precision", "method_recall", "method_f1"]
        }
        print("\n  Phase 9 vs Titles-Only (Phase 6):")
        for k, v in comparison["vs_titles_only"].items():
            print(f"    {k:30s}: {v:+.4f}")

    return {
        "test": "rag_calibrated_expansion",
        "decider": "calibrated",
        "sa_benchmark": {"summary": summary, "per_sa": per_sa},
        "comparison": comparison,
        "elapsed_s": round(total_elapsed, 1),
    }


# ============================================================
# Main
# ============================================================


def main():
    parser = argparse.ArgumentParser(description="RAG Evaluation Suite")
    parser.add_argument(
        "--phases",
        type=str,
        default="",
        help="Comma-separated phase numbers to run (e.g., 1,2,3,4). Default: all.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force rerun even if output exists.",
    )
    parser.add_argument(
        "--top-n",
        type=int,
        default=0,
        help="Override top-N (skip Phase 1 calibration).",
    )
    args = parser.parse_args()

    requested = (
        [int(p) for p in args.phases.split(",") if p.strip()] if args.phases else []
    )

    print("=" * 70)
    print("RAG EVALUATION SUITE")
    print(f"  Output: {OUTPUT_DIR}")
    print(f"  Phases: {requested or 'all'}")
    print(f"  Force: {args.force}")
    if args.top_n > 0:
        print(f"  Top-N override: {args.top_n}")
    print("=" * 70)

    # Initialize services (needed for phases 1-3, 5-8)
    needs_services = not requested or any(p in requested for p in [1, 2, 3, 5, 6, 7, 8, 9])
    G = store = client = evaluator = None

    if needs_services:
        print("\n  Initializing services...")
        G, store, client, evaluator = _init_services()
        print("  Services ready.")

    phase1_data = None
    phase2_data = None
    phase3_data = None
    phase4_data = None
    phase5_data = None
    phase6_data = None
    phase7_data = None
    phase8_data = None
    phase9_data = None
    top_n = args.top_n

    # Phase 1: Top-N Calibration
    if should_run("rag_phase1_threshold", requested, args.force):
        if top_n > 0:
            print(f"\n  Skipping Phase 1: using override top_n {top_n}")
            phase1_data = {"selected_top_n": top_n, "skipped": True}
        else:
            phase1_data = run_phase1(G, store, client, evaluator)
            save_phase("rag_phase1_threshold", phase1_data)
            top_n = phase1_data["selected_top_n"]
    else:
        phase1_data = load_phase("rag_phase1_threshold")
        if phase1_data and top_n == 0:
            top_n = phase1_data.get("selected_top_n", 30)

    if top_n == 0:
        top_n = 30
        print(f"\n  No top-N calibrated or specified, using default: {top_n}")

    # Phase 2: Full Benchmark
    if should_run("rag_phase2_benchmark", requested, args.force):
        phase2_data = run_phase2(G, store, client, evaluator, top_n)
        save_phase("rag_phase2_benchmark", phase2_data)
    else:
        phase2_data = load_phase("rag_phase2_benchmark")

    # Phase 3: HyDE A/B
    if should_run("rag_phase3_hyde", requested, args.force):
        phase3_data = run_phase3(G, store, client, evaluator, top_n)
        save_phase("rag_phase3_hyde", phase3_data)
    else:
        phase3_data = load_phase("rag_phase3_hyde")

    # Phase 4: Comparison Report
    if should_run("rag_phase4_comparison", requested, args.force):
        phase4_data = run_phase4()
        save_phase("rag_phase4_comparison", phase4_data)
    else:
        phase4_data = load_phase("rag_phase4_comparison")

    # Phase 5: Subset Evaluation
    if should_run("rag_phase5_subsets", requested, args.force):
        phase5_data = run_phase5(G, store, client, evaluator, top_n)
        save_phase("rag_phase5_subsets", phase5_data)
    else:
        phase5_data = load_phase("rag_phase5_subsets")

    # Phase 6: Titles-Only Baseline
    if should_run("rag_phase6_titles_only", requested, args.force):
        phase6_data = run_phase6(G, store, client, evaluator, top_n)
        save_phase("rag_phase6_titles_only", phase6_data)
    else:
        phase6_data = load_phase("rag_phase6_titles_only")

    # Phase 7: Max-Hops Sweep
    if should_run("rag_phase7_hops_sweep", requested, args.force):
        phase7_data = run_phase7(G, store, client, evaluator, top_n)
        save_phase("rag_phase7_hops_sweep", phase7_data)
    else:
        phase7_data = load_phase("rag_phase7_hops_sweep")

    # Phase 8: Retrieval-Enriched Expansion
    if should_run("rag_phase8_retrieval_enriched", requested, args.force):
        phase8_data = run_phase8(G, store, client, evaluator)
        save_phase("rag_phase8_retrieval_enriched", phase8_data)
    else:
        phase8_data = load_phase("rag_phase8_retrieval_enriched")

    # Phase 9: Calibrated Expansion
    if should_run("rag_phase9_calibrated", requested, args.force):
        phase9_data = run_phase9(G, store, client, evaluator)
        save_phase("rag_phase9_calibrated", phase9_data)
    else:
        phase9_data = load_phase("rag_phase9_calibrated")

    # Final summary
    print("\n" + "=" * 70)
    print("RAG EVALUATION COMPLETE")
    print("=" * 70)
    print(f"  Top-N: {top_n}")

    if phase2_data and "error" not in phase2_data:
        avgs = (
            phase2_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        print(f"  Avg Precision:     {avgs.get('method_precision', 0):.4f}")
        print(f"  Avg Recall:        {avgs.get('method_recall', 0):.4f}")
        print(f"  Avg F1:            {avgs.get('method_f1', 0):.4f}")
        print(f"  Avg Hit Rate:      {avgs.get('retrieval_hit_rate', 0):.4f}")
        print(f"  Avg RO F1:         {avgs.get('retrieval_only_f1', 0):.4f}")
        print(f"  Avg Survival Rate: {avgs.get('retrieval_survival_rate', 0):.4f}")
        print(f"  Avg LLM Calls:     {avgs.get('llm_calls_made', 0):.1f}")

    if phase3_data and "error" not in phase3_data:
        print(f"  HyDE F1 delta:     {phase3_data.get('avg_f1_delta', 0):+.4f}")
        print(f"  HyDE hitrate delta:{phase3_data.get('avg_hitrate_delta', 0):+.4f}")
        print(f"  HyDE RO F1 delta:  {phase3_data.get('avg_ro_f1_delta', 0):+.4f}")

    if phase5_data and "error" not in phase5_data:
        overall = phase5_data.get("overall", {})
        print(f"  Subset avg F1:     {overall.get('avg_f1', 0):.4f}")
        print(f"  Subset RO F1:      {overall.get('avg_retrieval_only_f1', 0):.4f}")
        print(f"  Subset count:      {phase5_data.get('evaluated', 0)}")

    if phase6_data and "error" not in phase6_data:
        p6_avgs = (
            phase6_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        p6_comp = phase6_data.get("comparison_with_rag", {})
        print(f"  Titles-Only P:     {p6_avgs.get('method_precision', 0):.4f}")
        print(f"  Titles-Only R:     {p6_avgs.get('method_recall', 0):.4f}")
        print(f"  Titles-Only F1:    {p6_avgs.get('method_f1', 0):.4f}")
        if p6_comp.get("deltas"):
            print(f"  vs RAG F1 delta:   {p6_comp['deltas'].get('method_f1', 0):+.4f}")
        if p6_comp.get("avg_seed_jaccard") is not None:
            print(f"  Seed Jaccard:      {p6_comp['avg_seed_jaccard']:.4f}")

    if phase7_data and "error" not in phase7_data:
        print("  Hops sweep:")
        for hops_str, data in phase7_data.get("results_by_hops", {}).items():
            a = data.get("summary", {}).get("averages", {})
            print(
                f"    hops={hops_str}: P={a.get('method_precision', 0):.3f} "
                f"R={a.get('method_recall', 0):.3f} "
                f"F1={a.get('method_f1', 0):.3f} "
                f"({a.get('avg_method_count', 0):.0f} methods)"
            )

    if phase8_data and "error" not in phase8_data:
        p8_avgs = (
            phase8_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        p8_comp = phase8_data.get("comparison", {})
        print("  Phase 8 (Retrieval-Enriched):")
        print(f"    Precision:       {p8_avgs.get('method_precision', 0):.4f}")
        print(f"    Recall:          {p8_avgs.get('method_recall', 0):.4f}")
        print(f"    F1:              {p8_avgs.get('method_f1', 0):.4f}")
        print(f"    Avg methods:     {p8_avgs.get('avg_method_count', 0):.1f}")
        if p8_comp.get("vs_rag"):
            print(f"    vs RAG F1:       {p8_comp['vs_rag'].get('method_f1', 0):+.4f}")
        if p8_comp.get("vs_titles_only"):
            print(
                f"    vs Titles F1:    "
                f"{p8_comp['vs_titles_only'].get('method_f1', 0):+.4f}"
            )

    if phase9_data and "error" not in phase9_data:
        p9_avgs = (
            phase9_data.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        )
        p9_comp = phase9_data.get("comparison", {})
        print("  Phase 9 (Calibrated):")
        print(f"    Precision:       {p9_avgs.get('method_precision', 0):.4f}")
        print(f"    Recall:          {p9_avgs.get('method_recall', 0):.4f}")
        print(f"    F1:              {p9_avgs.get('method_f1', 0):.4f}")
        print(f"    Avg methods:     {p9_avgs.get('avg_method_count', 0):.1f}")
        if p9_comp.get("vs_phase8"):
            print(
                f"    vs Phase 8 F1:   "
                f"{p9_comp['vs_phase8'].get('method_f1', 0):+.4f}"
            )
        if p9_comp.get("vs_rag"):
            print(f"    vs RAG F1:       {p9_comp['vs_rag'].get('method_f1', 0):+.4f}")

    print(f"\n  Results: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
