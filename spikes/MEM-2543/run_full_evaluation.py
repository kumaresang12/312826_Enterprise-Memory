#!/usr/bin/env python3
"""Full evaluation suite for the synthesis pipeline.

Runs against the live API at localhost:8001.
Outputs results to /tmp/full_evaluation_results.json and prints summary.
"""

import json
import sys
import time

import requests

BASE = "http://localhost:8001"
TIMEOUT = 600  # 10 min max per request


def api(method, path, body=None):
    """Call API endpoint, return parsed JSON."""
    url = f"{BASE}{path}"
    try:
        if method == "GET":
            r = requests.get(url, timeout=TIMEOUT)
        else:
            r = requests.post(url, json=body, timeout=TIMEOUT)
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e)}


def timed(label, fn):
    """Run fn, print timing, return result."""
    print(f"  [{label}] ...", end="", flush=True)
    t0 = time.time()
    result = fn()
    elapsed = time.time() - t0
    print(f" done ({elapsed:.1f}s)")
    return result, elapsed


# ============================================================
# Test suite
# ============================================================

results = {}

# --- 0. Health ---
print("=" * 70)
print("FULL EVALUATION SUITE")
print("=" * 70)

health = api("GET", "/health")
print(f"\nHealth: {health}")
if health.get("status") != "healthy":
    print("ERROR: Service unhealthy. Aborting.")
    sys.exit(1)

# --- 1. Ground truth summary ---
print("\n--- 1. Ground Truth Summary ---")
gt, _ = timed("all SAs", lambda: api("GET", "/evaluate/ground-truth"))
results["ground_truth"] = gt
print(f"  Standard Approaches: {gt.get('count', '?')}")
if "standard_approaches" in gt:
    for sa, info in sorted(gt["standard_approaches"].items()):
        print(f"    {sa}: {info['method_count']} methods, {info.get('variant_count', 0)} variants")

# --- 2. Expansion with accept_all (3 representative SAs) ---
print("\n--- 2. Expansion Tests (accept_all, SA-scoped groups) ---")
test_sas = [
    ("Transformation Strategy & Integrated Roadmap", "smallest"),
    ("SAP Core", "medium"),
    ("Data Platform Modernization", "variant-heavy"),
    ("Custom Software Development Agile", "agile"),
    ("Generative AI Agent Delivery", "AI-focused"),
]

expansion_results = {}
for sa_title, label in test_sas:
    query_data = api("GET", f"/evaluate/ground-truth/{sa_title}")
    query = query_data.get("query", f"Engagement for {sa_title}")

    def run_exp(q=query, sa=sa_title):
        return api("POST", "/expand", {
            "query": q, "decider": "accept_all", "sa_title": sa
        })

    exp, elapsed = timed(f"{sa_title} ({label})", run_exp)
    r = exp.get("result", {})
    expansion_results[sa_title] = {
        "method_count": len(r.get("steps", [])),
        "groups": len(r.get("selected_groups", [])),
        "stats": r.get("stats", {}),
        "elapsed_s": round(elapsed, 1),
    }
    print(f"    Methods: {len(r.get('steps', []))}, Groups: {len(r.get('selected_groups', []))}")

results["expansion_tests"] = expansion_results

# --- 3. Expansion evaluation against ground truth ---
print("\n--- 3. Expansion Evaluation (accept_all vs ground truth) ---")
eval_results = {}
for sa_title, label in test_sas:
    query_data = api("GET", f"/evaluate/ground-truth/{sa_title}")
    query = query_data.get("query", f"Engagement for {sa_title}")

    def run_eval(q=query, sa=sa_title):
        return api("POST", "/evaluate/expansion", {
            "query": q, "decider": "accept_all", "sa_title": sa
        })

    ev, elapsed = timed(f"{sa_title}", run_eval)
    evaluation = ev.get("evaluation", {})
    metrics = evaluation.get("metrics", {})
    eval_results[sa_title] = {
        "precision": metrics.get("method_precision", 0),
        "recall": metrics.get("method_recall", 0),
        "f1": metrics.get("method_f1", 0),
        "group_recall": metrics.get("method_group_recall", 0),
        "cross_cutting_recall": metrics.get("cross_cutting_recall", 0),
        "dep_completeness": metrics.get("dependency_completeness", 0),
        "variant_accuracy": metrics.get("variant_accuracy", 0),
        "correct": metrics.get("methods_correct", 0),
        "truth": metrics.get("methods_in_truth", 0),
        "result": metrics.get("methods_in_result", 0),
        "elapsed_s": round(elapsed, 1),
    }
    print(f"    P={metrics.get('method_precision',0):.3f} "
          f"R={metrics.get('method_recall',0):.3f} "
          f"F1={metrics.get('method_f1',0):.3f} "
          f"({metrics.get('methods_correct',0)}/{metrics.get('methods_in_truth',0)})")

results["expansion_evaluation"] = eval_results

# --- 4. Keyword decider evaluation (3 SAs) ---
print("\n--- 4. Keyword Decider Evaluation ---")
keyword_results = {}
for sa_title, label in test_sas[:3]:
    query_data = api("GET", f"/evaluate/ground-truth/{sa_title}")
    query = query_data.get("query", f"Engagement for {sa_title}")

    def run_kw(q=query, sa=sa_title):
        return api("POST", "/evaluate/expansion", {
            "query": q, "decider": "keyword", "sa_title": sa
        })

    ev, elapsed = timed(f"{sa_title}", run_kw)
    evaluation = ev.get("evaluation", {})
    metrics = evaluation.get("metrics", {})
    keyword_results[sa_title] = {
        "precision": metrics.get("method_precision", 0),
        "recall": metrics.get("method_recall", 0),
        "f1": metrics.get("method_f1", 0),
        "correct": metrics.get("methods_correct", 0),
        "truth": metrics.get("methods_in_truth", 0),
        "result": metrics.get("methods_in_result", 0),
        "elapsed_s": round(elapsed, 1),
    }
    print(f"    P={metrics.get('method_precision',0):.3f} "
          f"R={metrics.get('method_recall',0):.3f} "
          f"F1={metrics.get('method_f1',0):.3f} "
          f"({metrics.get('methods_correct',0)}/{metrics.get('methods_in_truth',0)})")

results["keyword_evaluation"] = keyword_results

# --- 5. Grounded Synthesis (5 SAs) ---
print("\n--- 5. Grounded Synthesis ---")
synthesis_results = {}
for sa_title, label in test_sas:
    query_data = api("GET", f"/evaluate/ground-truth/{sa_title}")
    query = query_data.get("query", f"Engagement for {sa_title}")

    def run_synth(q=query, sa=sa_title):
        return api("POST", "/synthesize", {
            "query": q, "decider": "accept_all", "sa_title": sa
        })

    synth, elapsed = timed(f"{sa_title}", run_synth)
    if "error" in synth:
        synthesis_results[sa_title] = {"error": synth["error"], "elapsed_s": round(elapsed, 1)}
        print(f"    ERROR: {synth['error'][:80]}")
        continue

    plan = synth.get("plan", {})
    val = synth.get("validation", {})
    ctx = synth.get("context_stats", {})

    total_steps = sum(len(p.get("steps", [])) for p in plan.get("phases", []))
    synthesis_results[sa_title] = {
        "plan_title": plan.get("plan_title", ""),
        "phases": len(plan.get("phases", [])),
        "steps": total_steps,
        "governance": len(plan.get("governance_methods", [])),
        "valid": val.get("is_valid", False),
        "nid_coverage": val.get("nid_coverage", 0),
        "groundedness": val.get("groundedness_score", 0),
        "hallucinated": len(val.get("hallucinated_nids", [])),
        "ordering_violations": val.get("ordering_violations", 0),
        "context_methods": ctx.get("method_count", 0),
        "context_tokens": ctx.get("token_estimate", 0),
        "context_tiers": ctx.get("tier_distribution", {}),
        "elapsed_s": round(elapsed, 1),
    }
    print(f"    Phases: {len(plan.get('phases', []))}, Steps: {total_steps}, "
          f"Valid: {val.get('is_valid')}, Groundedness: {val.get('groundedness_score', 0):.3f}, "
          f"Hallucinated: {len(val.get('hallucinated_nids', []))}")

results["synthesis"] = synthesis_results

# --- 6. Grounded vs Ungrounded Comparisons (5 SAs) ---
print("\n--- 6. Grounded vs Ungrounded Comparisons ---")
comparison_results = {}
for sa_title, label in test_sas:
    query_data = api("GET", f"/evaluate/ground-truth/{sa_title}")
    query = query_data.get("query", f"Engagement for {sa_title}")

    def run_cmp(q=query, sa=sa_title):
        return api("POST", "/synthesize/compare", {
            "query": q, "decider": "accept_all", "sa_title": sa
        })

    cmp, elapsed = timed(f"{sa_title}", run_cmp)
    if "error" in cmp:
        comparison_results[sa_title] = {"error": cmp["error"], "elapsed_s": round(elapsed, 1)}
        print(f"    ERROR: {cmp['error'][:80]}")
        continue

    m = cmp.get("metrics", {})
    comparison_results[sa_title] = {
        "grounded_phases": m.get("grounded_phases", 0),
        "grounded_steps": m.get("grounded_steps", 0),
        "grounded_governance": m.get("grounded_governance", 0),
        "grounded_groundedness": m.get("grounded_groundedness", 0),
        "grounded_hallucinated": m.get("grounded_hallucinated", 0),
        "grounded_ordering_violations": m.get("grounded_ordering_violations", 0),
        "grounded_nid_coverage": m.get("grounded_nid_coverage", 0),
        "ungrounded_phases": m.get("ungrounded_phases", 0),
        "ungrounded_steps": m.get("ungrounded_steps", 0),
        "ungrounded_governance": m.get("ungrounded_governance", 0),
        "context_tokens": m.get("context_token_estimate", 0),
        "elapsed_s": round(elapsed, 1),
        "grounded_plan": cmp.get("grounded_plan", {}),
        "ungrounded_plan": cmp.get("ungrounded_plan", {}),
    }
    print(f"    Grounded: {m.get('grounded_steps',0)} steps, "
          f"groundedness={m.get('grounded_groundedness',0):.3f}, "
          f"hallucinated={m.get('grounded_hallucinated',0)}")
    print(f"    Ungrounded: {m.get('ungrounded_steps',0)} steps")

results["comparisons"] = comparison_results

# --- 7. LLM Decider smoke test (1 SA) ---
print("\n--- 7. LLM Decider Smoke Test ---")


def run_llm_test():
    return api("POST", "/evaluate/expansion", {
        "query": "We are defining a transformation strategy and building an integrated roadmap.",
        "decider": "llm",
        "sa_title": "Transformation Strategy & Integrated Roadmap",
    })


llm_result, llm_elapsed = timed("Transformation Strategy (LLM)", run_llm_test)
llm_eval = llm_result.get("evaluation", {})
llm_metrics = llm_eval.get("metrics", {})
llm_stats = llm_result.get("expansion", {}).get("stats", {})
results["llm_decider"] = {
    "precision": llm_metrics.get("method_precision", 0),
    "recall": llm_metrics.get("method_recall", 0),
    "f1": llm_metrics.get("method_f1", 0),
    "correct": llm_metrics.get("methods_correct", 0),
    "truth": llm_metrics.get("methods_in_truth", 0),
    "result": llm_metrics.get("methods_in_result", 0),
    "expansion_stats": llm_stats,
    "elapsed_s": round(llm_elapsed, 1),
}
print(f"    P={llm_metrics.get('method_precision',0):.3f} "
      f"R={llm_metrics.get('method_recall',0):.3f} "
      f"F1={llm_metrics.get('method_f1',0):.3f} "
      f"({llm_metrics.get('methods_correct',0)}/{llm_metrics.get('methods_in_truth',0)})")
print(f"    Stats: {llm_stats}")

# --- Save results ---
output_path = "/tmp/full_evaluation_results.json"
with open(output_path, "w") as f:
    json.dump(results, f, indent=2, default=str)
print(f"\n{'=' * 70}")
print(f"Full results saved to {output_path}")
print(f"{'=' * 70}")
