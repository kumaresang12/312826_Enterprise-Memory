#!/usr/bin/env python3
"""PLAN2 evaluation suite — measures precision improvements, subset handling,
expansion approaches, HyDE impact, and edge case investigation.

CLI: python run_plan2_evaluation.py [--phases 1,2,3,4,5] [--force] [--base-url URL]
Results saved to staging/evaluation/ after each phase.
Resume: skips phases where output already exists (unless --force).

PHASES:
  Phase 1: Baseline (accept_all, all 7 benchmarks)
  Phase 2: LLM decider (all 7 benchmarks)
  Phase 3: Group scoping A/B (5 SAs, with vs without descriptions)
  Phase 4: HyDE comparison (5 SAs, with vs without HyDE)
  Phase 5: Edge case analysis (from Phase 2 data)
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

_BASE_URL = "http://localhost:8001"
TIMEOUT = 1800  # 30 min per request (LLM expansion can be very slow for large SAs)
OUTPUT_DIR = Path(__file__).parent / "staging" / "evaluation"


def _set_base_url(url: str) -> None:
    global _BASE_URL
    _BASE_URL = url

REPRESENTATIVE_SAS = [
    "Operations Managed Services (Pre-Release)",  # High performer (F1 ~0.58, P ~0.49)
    "Application Migration & Modernization for Rehosting",  # Worst case (F1 ~0.26, P ~0.15)
    "Oracle Fusion Transformation (Pre-Release)",  # Variant failure (variant acc 0.0)
    "SAP Core",  # Mid-range ERP
    "Data Platform Modernization",  # Mid-range data
]


def api(method: str, path: str, body: dict | None = None) -> dict:
    """Call API endpoint, return parsed JSON."""
    url = f"{_BASE_URL}{path}"
    try:
        if method == "GET":
            r = requests.get(url, timeout=TIMEOUT)
        else:
            r = requests.post(url, json=body, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except requests.exceptions.Timeout:
        return {"error": f"Timeout after {TIMEOUT}s for {path}"}
    except Exception as e:
        return {"error": str(e)}


def timed(label: str, fn):
    """Run fn, print timing, return (result, elapsed_seconds)."""
    print(f"  [{label}] ...", end="", flush=True)
    t0 = time.time()
    result = fn()
    elapsed = time.time() - t0
    print(f" done ({elapsed:.1f}s)")
    return result, elapsed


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
    phase_num = int(phase_name.split("_")[0].replace("phase", ""))
    if requested_phases and phase_num not in requested_phases:
        return False
    if not force:
        existing = load_phase(phase_name)
        if existing and "error" not in existing:
            print(f"\n  Phase {phase_num} already complete. Use --force to rerun.")
            return False
    return True


# ============================================================
# Phase 1: Baseline (accept_all)
# ============================================================


def run_phase1() -> dict:
    """Run all 7 benchmarks with accept_all decider."""
    print("\n" + "=" * 70)
    print("PHASE 1: Baseline (accept_all — recall ceiling)")
    print("=" * 70)

    result, elapsed = timed(
        "All benchmarks (accept_all)",
        lambda: api("POST", "/evaluate/benchmark?decider=accept_all"),
    )

    if "error" in result:
        print(f"  ERROR: {result['error'][:120]}")
        return {"error": result["error"], "elapsed_s": round(elapsed, 1)}

    # Print summary
    sa_bench = result.get("sa_benchmark", {})
    summary = sa_bench.get("summary", {})
    avgs = summary.get("averages", {})
    print(f"\n  SA Benchmark (27 SAs):")
    print(f"    Avg Precision: {avgs.get('method_precision', 0):.4f}")
    print(f"    Avg Recall:    {avgs.get('method_recall', 0):.4f}")
    print(f"    Avg F1:        {avgs.get('method_f1', 0):.4f}")
    print(f"    Avg Group P:   {avgs.get('method_group_precision', 0):.4f}")
    print(f"    Avg Group R:   {avgs.get('method_group_recall', 0):.4f}")

    subset = result.get("subset_evaluation", {})
    for stype, sdata in subset.get("summary_by_type", {}).items():
        print(f"  Subset ({stype}): P={sdata['avg_precision']:.4f} "
              f"R={sdata['avg_recall']:.4f} F1={sdata['avg_f1']:.4f}")

    exp = result.get("expansion_approaches", {})
    for mode, mdata in exp.get("summary_by_mode", {}).items():
        print(f"  Expansion ({mode}): P={mdata['avg_precision']:.4f} "
              f"R={mdata['avg_recall']:.4f} F1={mdata['avg_f1']:.4f}")

    result["elapsed_s"] = round(elapsed, 1)
    return result


# ============================================================
# Phase 2: LLM Decider Full Benchmark
# ============================================================


def _load_partial(name: str) -> dict:
    """Load partial per-SA progress file."""
    path = OUTPUT_DIR / f"{name}_partial.json"
    if path.exists():
        with open(path) as f:
            return json.load(f)
    return {}


def _save_partial(name: str, data: dict) -> None:
    """Save partial per-SA progress for resumability."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / f"{name}_partial.json"
    with open(path, "w") as f:
        json.dump(data, f, indent=2, default=str)


def run_phase2() -> dict:
    """Evaluate LLM decider per-SA via /evaluate/expansion with resumability."""
    print("\n" + "=" * 70)
    print("PHASE 2: LLM Decider (per-SA evaluation)")
    print("=" * 70)

    # Get all SA titles
    gt_resp = api("GET", "/evaluate/ground-truth")
    if "error" in gt_resp:
        return {"error": gt_resp["error"]}
    all_sas = sorted(gt_resp.get("standard_approaches", {}).keys())
    print(f"  {len(all_sas)} Standard Approaches to evaluate")

    # Load any partial progress
    per_sa = _load_partial("phase2_llm")
    completed = set(per_sa.keys())
    remaining = [sa for sa in all_sas if sa not in completed]
    if completed:
        print(f"  Resuming: {len(completed)} done, {len(remaining)} remaining")

    total_t0 = time.time()

    for i, sa_title in enumerate(remaining, start=len(completed) + 1):
        res, elapsed = timed(
            f"[{i}/{len(all_sas)}] {sa_title[:45]}",
            lambda sa=sa_title: api(
                "POST", "/evaluate/expansion",
                {"query": "", "decider": "llm", "sa_title": sa},
            ),
        )

        evaluation = res.get("evaluation", {})
        metrics = evaluation.get("metrics", {})
        expansion = res.get("expansion", {})

        per_sa[sa_title] = {
            "precision": metrics.get("method_precision", 0),
            "recall": metrics.get("method_recall", 0),
            "f1": metrics.get("method_f1", 0),
            "method_group_precision": metrics.get("method_group_precision", 0),
            "method_group_recall": metrics.get("method_group_recall", 0),
            "variant_accuracy": metrics.get("variant_accuracy", 0),
            "dependency_completeness": metrics.get("dependency_completeness", 0),
            "cross_cutting_recall": metrics.get("cross_cutting_recall", 0),
            "correct": metrics.get("methods_correct", 0),
            "truth": metrics.get("methods_in_truth", 0),
            "result": metrics.get("methods_in_result", 0),
            "missing": metrics.get("methods_missing", 0),
            "extra": metrics.get("methods_extra", 0),
            "truth_groups": metrics.get("groups_in_truth", 0),
            "result_groups": metrics.get("groups_in_result", 0),
            "groups_correct": metrics.get("groups_correct", 0),
            "groups_selected": expansion.get("selected_groups", []),
            "stats": expansion.get("stats", {}),
            "decider_stats": res.get("decider_stats", {}),
            "elapsed_s": round(elapsed, 1),
        }

        print(f"      P={metrics.get('method_precision', 0):.3f} "
              f"R={metrics.get('method_recall', 0):.3f} "
              f"F1={metrics.get('method_f1', 0):.3f} "
              f"({metrics.get('methods_correct', 0)}/{metrics.get('methods_in_truth', 0)}) "
              f"GP={metrics.get('method_group_precision', 0):.3f}")

        # Save progress after each SA
        _save_partial("phase2_llm", per_sa)

    total_elapsed = time.time() - total_t0

    # Compute aggregates
    sas_done = [m for m in per_sa.values() if m.get("truth", 0) > 0]
    n = len(sas_done)
    avg = lambda key: round(sum(m[key] for m in sas_done) / n, 4) if n else 0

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
        },
    }

    print(f"\n  SA Benchmark ({n} SAs):")
    for k, v in summary["averages"].items():
        print(f"    {k:30s}: {v:.4f}")
    print(f"\n  Per-SA Detail:")
    for sa_title, m in sorted(per_sa.items()):
        print(f"    {sa_title[:45]:45s}  P={m['precision']:.3f} R={m['recall']:.3f} "
              f"F1={m['f1']:.3f} ({m['correct']}/{m['truth']})")

    return {
        "test": "llm_per_sa",
        "decider": "llm",
        "sa_benchmark": {"summary": summary, "per_sa": per_sa},
        "elapsed_s": round(total_elapsed, 1),
    }


# ============================================================
# Phase 3: Group Scoping A/B
# ============================================================


def run_phase3() -> dict:
    """Compare group scoping with vs without descriptions."""
    print("\n" + "=" * 70)
    print("PHASE 3: Group Scoping A/B (descriptions vs title-only)")
    print("=" * 70)

    results = {}
    for sa_title in REPRESENTATIVE_SAS:
        print(f"\n  SA: {sa_title}")

        # With descriptions (default)
        res_with, t_with = timed("with descriptions", lambda sa=sa_title: api(
            "POST", "/evaluate/expansion",
            {"query": "", "decider": "llm", "sa_title": sa,
             "use_descriptions": True},
        ))

        # Without descriptions
        res_without, t_without = timed("without descriptions", lambda sa=sa_title: api(
            "POST", "/evaluate/expansion",
            {"query": "", "decider": "llm", "sa_title": sa,
             "use_descriptions": False},
        ))

        m_with = res_with.get("evaluation", {}).get("metrics", {})
        m_without = res_without.get("evaluation", {}).get("metrics", {})
        e_with = res_with.get("expansion", {})
        e_without = res_without.get("expansion", {})

        entry = {
            "with_descriptions": {
                "precision": m_with.get("method_precision", 0),
                "recall": m_with.get("method_recall", 0),
                "f1": m_with.get("method_f1", 0),
                "group_precision": m_with.get("method_group_precision", 0),
                "group_recall": m_with.get("method_group_recall", 0),
                "groups_selected": e_with.get("selected_groups", []),
                "method_count": e_with.get("method_count", 0),
                "elapsed_s": round(t_with, 1),
            },
            "without_descriptions": {
                "precision": m_without.get("method_precision", 0),
                "recall": m_without.get("method_recall", 0),
                "f1": m_without.get("method_f1", 0),
                "group_precision": m_without.get("method_group_precision", 0),
                "group_recall": m_without.get("method_group_recall", 0),
                "groups_selected": e_without.get("selected_groups", []),
                "method_count": e_without.get("method_count", 0),
                "elapsed_s": round(t_without, 1),
            },
        }

        # Print comparison
        p_delta = (m_with.get("method_precision", 0)
                   - m_without.get("method_precision", 0))
        gp_delta = (m_with.get("method_group_precision", 0)
                    - m_without.get("method_group_precision", 0))
        print(f"    With:    P={m_with.get('method_precision', 0):.3f} "
              f"R={m_with.get('method_recall', 0):.3f} "
              f"GP={m_with.get('method_group_precision', 0):.3f} "
              f"groups={len(e_with.get('selected_groups', []))}")
        print(f"    Without: P={m_without.get('method_precision', 0):.3f} "
              f"R={m_without.get('method_recall', 0):.3f} "
              f"GP={m_without.get('method_group_precision', 0):.3f} "
              f"groups={len(e_without.get('selected_groups', []))}")
        print(f"    Delta:   P={p_delta:+.3f}  GP={gp_delta:+.3f}")

        entry["precision_delta"] = round(p_delta, 4)
        entry["group_precision_delta"] = round(gp_delta, 4)
        results[sa_title] = entry

    # Aggregate
    avg_p_delta = sum(r["precision_delta"] for r in results.values()) / len(results)
    avg_gp_delta = sum(r["group_precision_delta"] for r in results.values()) / len(results)

    return {
        "test": "group_scoping_ab",
        "sa_count": len(results),
        "avg_precision_delta": round(avg_p_delta, 4),
        "avg_group_precision_delta": round(avg_gp_delta, 4),
        "per_sa": results,
    }


# ============================================================
# Phase 4: HyDE Comparison
# ============================================================


def run_phase4() -> dict:
    """Compare expansion with vs without HyDE query transformation."""
    print("\n" + "=" * 70)
    print("PHASE 4: HyDE Comparison")
    print("=" * 70)

    results = {}
    for sa_title in REPRESENTATIVE_SAS:
        print(f"\n  SA: {sa_title}")

        # Without HyDE
        res_no, t_no = timed("no HyDE", lambda sa=sa_title: api(
            "POST", "/evaluate/expansion",
            {"query": "", "decider": "llm", "sa_title": sa, "use_hyde": False},
        ))

        # With HyDE
        res_yes, t_yes = timed("with HyDE", lambda sa=sa_title: api(
            "POST", "/evaluate/expansion",
            {"query": "", "decider": "llm", "sa_title": sa, "use_hyde": True},
        ))

        m_no = res_no.get("evaluation", {}).get("metrics", {})
        m_yes = res_yes.get("evaluation", {}).get("metrics", {})
        e_no = res_no.get("expansion", {})
        e_yes = res_yes.get("expansion", {})

        entry = {
            "no_hyde": {
                "precision": m_no.get("method_precision", 0),
                "recall": m_no.get("method_recall", 0),
                "f1": m_no.get("method_f1", 0),
                "group_precision": m_no.get("method_group_precision", 0),
                "group_recall": m_no.get("method_group_recall", 0),
                "method_count": e_no.get("method_count", 0),
                "elapsed_s": round(t_no, 1),
            },
            "with_hyde": {
                "precision": m_yes.get("method_precision", 0),
                "recall": m_yes.get("method_recall", 0),
                "f1": m_yes.get("method_f1", 0),
                "group_precision": m_yes.get("method_group_precision", 0),
                "group_recall": m_yes.get("method_group_recall", 0),
                "method_count": e_yes.get("method_count", 0),
                "elapsed_s": round(t_yes, 1),
            },
        }

        f1_delta = m_yes.get("method_f1", 0) - m_no.get("method_f1", 0)
        p_delta = m_yes.get("method_precision", 0) - m_no.get("method_precision", 0)
        r_delta = m_yes.get("method_recall", 0) - m_no.get("method_recall", 0)

        print(f"    No HyDE:   P={m_no.get('method_precision', 0):.3f} "
              f"R={m_no.get('method_recall', 0):.3f} "
              f"F1={m_no.get('method_f1', 0):.3f}")
        print(f"    With HyDE: P={m_yes.get('method_precision', 0):.3f} "
              f"R={m_yes.get('method_recall', 0):.3f} "
              f"F1={m_yes.get('method_f1', 0):.3f}")
        print(f"    Delta:     P={p_delta:+.3f} R={r_delta:+.3f} F1={f1_delta:+.3f} "
              f"(+{t_yes - t_no:.0f}s latency)")

        entry["f1_delta"] = round(f1_delta, 4)
        entry["precision_delta"] = round(p_delta, 4)
        entry["recall_delta"] = round(r_delta, 4)
        entry["latency_delta_s"] = round(t_yes - t_no, 1)
        results[sa_title] = entry

    # Aggregate
    avg_f1_delta = sum(r["f1_delta"] for r in results.values()) / len(results)
    avg_latency = sum(r["latency_delta_s"] for r in results.values()) / len(results)

    return {
        "test": "hyde_comparison",
        "sa_count": len(results),
        "avg_f1_delta": round(avg_f1_delta, 4),
        "avg_latency_overhead_s": round(avg_latency, 1),
        "per_sa": results,
    }


# ============================================================
# Phase 5: Edge Case Analysis
# ============================================================


def run_phase5(phase2_data: dict) -> dict:
    """Analyze edge cases from Phase 2 data.

    Phase 2 stores per-SA metrics as flat fields in sa_benchmark.per_sa (a dict
    keyed by SA title). This function derives edge case categories from those
    flat fields — variant_accuracy, dependency_completeness, stats.gap_methods_added,
    etc. — rather than expecting separate top-level benchmark result objects.
    """
    print("\n" + "=" * 70)
    print("PHASE 5: Edge Case Analysis")
    print("=" * 70)

    sa_bench = phase2_data.get("sa_benchmark", {})
    per_sa = sa_bench.get("per_sa", {})

    edge_cases = {}

    # Edge Case A: Root cascade — identify SAs where precision is very low
    print("\n  Edge Case A: Root cascade / over-expansion")
    low_precision_sas = [
        (sa, m) for sa, m in per_sa.items()
        if m.get("precision", 1) < 0.3 and m.get("result", 0) > 0
    ]
    low_precision_sas.sort(key=lambda x: x[1].get("precision", 1))
    edge_cases["root_cascade"] = {
        "description": "SAs with precision < 0.3 — likely over-expansion from roots",
        "count": len(low_precision_sas),
        "sas": [
            {
                "sa_title": sa,
                "precision": m["precision"],
                "recall": m["recall"],
                "result_methods": m.get("result", 0),
                "truth_methods": m.get("truth", 0),
                "extra": m.get("extra", 0),
            }
            for sa, m in low_precision_sas[:5]
        ],
    }
    for sa, m in low_precision_sas[:3]:
        print(
            f"    {sa[:50]:50s} P={m['precision']:.3f} "
            f"({m.get('result', 0)} result vs {m.get('truth', 0)} truth)"
        )

    # Edge Case E: Variant selection accuracy (derived from per-SA flat fields)
    print("\n  Edge Case E: Variant selection")
    variant_entries = []
    for sa, m in per_sa.items():
        va = m.get("variant_accuracy")
        if va is not None:
            variant_entries.append({"sa_title": sa, "accuracy": va})
    avg_variant_acc = (
        sum(v["accuracy"] for v in variant_entries) / len(variant_entries)
        if variant_entries
        else 0
    )
    low_variant = [v for v in variant_entries if v["accuracy"] < 0.5]
    low_variant.sort(key=lambda v: v["accuracy"])
    edge_cases["variant_selection"] = {
        "description": "SAs with variant accuracy < 0.5",
        "average_accuracy": round(avg_variant_acc, 4),
        "count": len(low_variant),
        "sas": low_variant[:5],
    }
    print(f"    Average variant accuracy: {avg_variant_acc:.4f}")
    for v in low_variant[:3]:
        print(f"    {v['sa_title'][:50]:50s} acc={v['accuracy']:.3f}")

    # Edge Case: High gap ratio (derived from per-SA stats)
    print("\n  Edge Case: Gap detection ratio")
    gap_entries = []
    for sa, m in per_sa.items():
        stats = m.get("stats", {})
        gap_added = stats.get("gap_methods_added", 0)
        total = m.get("result", 0)
        if total > 0:
            gap_ratio = gap_added / total
            gap_entries.append({
                "sa_title": sa,
                "gap_methods": gap_added,
                "total_methods": total,
                "gap_ratio": round(gap_ratio, 4),
            })
    overall_gap_ratio = (
        sum(g["gap_ratio"] for g in gap_entries) / len(gap_entries) if gap_entries else 0
    )
    high_gap = [g for g in gap_entries if g["gap_ratio"] > 0.3]
    high_gap.sort(key=lambda g: g["gap_ratio"], reverse=True)
    edge_cases["high_gap_ratio"] = {
        "description": "SAs with gap ratio > 0.3",
        "overall_gap_ratio": round(overall_gap_ratio, 4),
        "count": len(high_gap),
        "sas": high_gap[:5],
    }
    print(f"    Overall gap ratio: {overall_gap_ratio:.4f}")
    for g in high_gap[:3]:
        print(
            f"    {g['sa_title'][:50]:50s} gap_ratio={g['gap_ratio']:.3f} "
            f"({g['gap_methods']}/{g['total_methods']})"
        )

    # Edge Case: Low dependency completeness (derived from per-SA flat fields)
    print("\n  Edge Case: Dependency completeness")
    dep_entries = []
    for sa, m in per_sa.items():
        dc = m.get("dependency_completeness")
        if dc is not None:
            unresolved = m.get("stats", {}).get("unresolved_deliverables", 0)
            dep_entries.append({
                "sa_title": sa,
                "completeness": dc,
                "unresolved": unresolved,
            })
    avg_completeness = (
        sum(d["completeness"] for d in dep_entries) / len(dep_entries)
        if dep_entries
        else 0
    )
    low_dep = [d for d in dep_entries if d["completeness"] < 0.7]
    low_dep.sort(key=lambda d: d["completeness"])
    edge_cases["low_dependency_completeness"] = {
        "description": "SAs with dependency completeness < 0.7",
        "average_completeness": round(avg_completeness, 4),
        "count": len(low_dep),
        "sas": low_dep[:5],
    }
    print(f"    Average completeness: {avg_completeness:.4f}")
    for d in low_dep[:3]:
        print(
            f"    {d['sa_title'][:50]:50s} completeness={d['completeness']:.3f} "
            f"({d['unresolved']} unresolved)"
        )

    # Edge Case: Group precision vs recall trade-off
    print("\n  Edge Case: Group precision/recall trade-off")
    group_issues = [
        (sa, m)
        for sa, m in per_sa.items()
        if m.get("method_group_precision", 1) < 0.5
        or m.get("method_group_recall", 1) < 0.5
    ]
    edge_cases["group_precision_recall"] = {
        "description": "SAs with group precision or recall < 0.5",
        "count": len(group_issues),
        "sas": [
            {
                "sa_title": sa,
                "group_precision": m.get("method_group_precision", 0),
                "group_recall": m.get("method_group_recall", 0),
            }
            for sa, m in group_issues[:5]
        ],
    }

    return {
        "test": "edge_case_analysis",
        "source": "phase2_llm_benchmark",
        "edge_cases": edge_cases,
    }


# ============================================================
# Summary builder
# ============================================================


def build_summary(
    phase1: dict | None,
    phase2: dict | None,
    phase3: dict | None,
    phase4: dict | None,
    phase5: dict | None,
) -> dict:
    """Build cross-phase summary."""
    summary = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S")}

    if phase1 and phase2:
        p1_avgs = phase1.get("sa_benchmark", {}).get("summary", {}).get("averages", {})
        p2_avgs = phase2.get("sa_benchmark", {}).get("summary", {}).get("averages", {})

        summary["accept_all_vs_llm"] = {
            "accept_all": {
                "avg_precision": p1_avgs.get("method_precision", 0),
                "avg_recall": p1_avgs.get("method_recall", 0),
                "avg_f1": p1_avgs.get("method_f1", 0),
            },
            "llm": {
                "avg_precision": p2_avgs.get("method_precision", 0),
                "avg_recall": p2_avgs.get("method_recall", 0),
                "avg_f1": p2_avgs.get("method_f1", 0),
            },
            "precision_improvement": round(
                p2_avgs.get("method_precision", 0) - p1_avgs.get("method_precision", 0),
                4,
            ),
            "recall_delta": round(
                p2_avgs.get("method_recall", 0) - p1_avgs.get("method_recall", 0),
                4,
            ),
            "f1_delta": round(
                p2_avgs.get("method_f1", 0) - p1_avgs.get("method_f1", 0),
                4,
            ),
        }

    if phase3:
        summary["descriptions_impact"] = {
            "avg_precision_delta": phase3.get("avg_precision_delta", 0),
            "avg_group_precision_delta": phase3.get("avg_group_precision_delta", 0),
        }

    if phase4:
        summary["hyde_impact"] = {
            "avg_f1_delta": phase4.get("avg_f1_delta", 0),
            "avg_latency_overhead_s": phase4.get("avg_latency_overhead_s", 0),
        }

    if phase5:
        edge_cases = phase5.get("edge_cases", {})
        summary["edge_case_counts"] = {
            k: v.get("count", 0) for k, v in edge_cases.items()
        }

    return summary


# ============================================================
# Main
# ============================================================


def main():
    parser = argparse.ArgumentParser(description="PLAN2 Evaluation Suite")
    parser.add_argument(
        "--phases",
        type=str,
        default="",
        help="Comma-separated phase numbers to run (e.g., 1,2,3). Default: all.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force rerun even if output exists.",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=_BASE_URL,
        help="API base URL (default: http://localhost:8001)",
    )
    args = parser.parse_args()

    _set_base_url(args.base_url)

    requested = [int(p) for p in args.phases.split(",") if p.strip()] if args.phases else []

    print("=" * 70)
    print("PLAN2 EVALUATION SUITE")
    print(f"  API: {_BASE_URL}")
    print(f"  Output: {OUTPUT_DIR}")
    print(f"  Phases: {requested or 'all'}")
    print(f"  Force: {args.force}")
    print("=" * 70)

    # Health check — skip if only running Phase 5 (offline analysis)
    needs_api = not requested or any(p in requested for p in [1, 2, 3, 4])
    if needs_api:
        health = api("GET", "/health")
        if health.get("status") != "healthy":
            print(f"ERROR: Service unhealthy: {health}")
            sys.exit(1)
        print(f"Health: {health['status']}")
    else:
        print("Skipping health check (offline phases only)")

    phase1_data = None
    phase2_data = None
    phase3_data = None
    phase4_data = None
    phase5_data = None

    # Phase 1
    if should_run("phase1_accept_all", requested, args.force):
        phase1_data = run_phase1()
        save_phase("phase1_accept_all", phase1_data)
    else:
        phase1_data = load_phase("phase1_accept_all")

    # Phase 2
    if should_run("phase2_llm_benchmark", requested, args.force):
        phase2_data = run_phase2()
        save_phase("phase2_llm_benchmark", phase2_data)
    else:
        phase2_data = load_phase("phase2_llm_benchmark")

    # Phase 3
    if should_run("phase3_group_scoping_ab", requested, args.force):
        phase3_data = run_phase3()
        save_phase("phase3_group_scoping_ab", phase3_data)
    else:
        phase3_data = load_phase("phase3_group_scoping_ab")

    # Phase 4
    if should_run("phase4_hyde_comparison", requested, args.force):
        phase4_data = run_phase4()
        save_phase("phase4_hyde_comparison", phase4_data)
    else:
        phase4_data = load_phase("phase4_hyde_comparison")

    # Phase 5
    if should_run("phase5_edge_cases", requested, args.force):
        if phase2_data and "error" not in phase2_data:
            phase5_data = run_phase5(phase2_data)
            save_phase("phase5_edge_cases", phase5_data)
        else:
            print("\n  Phase 5 requires Phase 2 data. Skipping.")
    else:
        phase5_data = load_phase("phase5_edge_cases")

    # Build and save summary
    summary = build_summary(phase1_data, phase2_data, phase3_data, phase4_data, phase5_data)
    save_phase("plan2_summary", summary)

    # Print final summary
    print("\n" + "=" * 70)
    print("PLAN2 EVALUATION COMPLETE")
    print("=" * 70)

    if "accept_all_vs_llm" in summary:
        comp = summary["accept_all_vs_llm"]
        print(f"\n  accept_all -> LLM decider:")
        print(f"    Precision: {comp['accept_all']['avg_precision']:.4f} -> "
              f"{comp['llm']['avg_precision']:.4f} ({comp['precision_improvement']:+.4f})")
        print(f"    Recall:    {comp['accept_all']['avg_recall']:.4f} -> "
              f"{comp['llm']['avg_recall']:.4f} ({comp['recall_delta']:+.4f})")
        print(f"    F1:        {comp['accept_all']['avg_f1']:.4f} -> "
              f"{comp['llm']['avg_f1']:.4f} ({comp['f1_delta']:+.4f})")

    if "descriptions_impact" in summary:
        desc = summary["descriptions_impact"]
        print(f"\n  Group descriptions impact:")
        print(f"    Avg precision delta: {desc['avg_precision_delta']:+.4f}")
        print(f"    Avg group precision delta: {desc['avg_group_precision_delta']:+.4f}")

    if "hyde_impact" in summary:
        hyde = summary["hyde_impact"]
        print(f"\n  HyDE impact:")
        print(f"    Avg F1 delta: {hyde['avg_f1_delta']:+.4f}")
        print(f"    Avg latency overhead: {hyde['avg_latency_overhead_s']:.1f}s")

    print(f"\n  Results: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
