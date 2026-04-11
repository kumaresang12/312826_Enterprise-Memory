"""Test the split approach with descriptions included in the grouping prompt.

Identical to test_split_approach.py except Step 1 includes stepDescription
alongside method names, giving the LLM better context for exclusion decisions.
"""

import json
import re
import time
from pathlib import Path

import requests

OPENAI_KEY = ""
PLANS_DIR = Path(__file__).parent / "output" / "plans"
OUTPUT_DIR = Path(__file__).parent / "output" / "synthesised"


# ---------------------------------------------------------------------------
# Step 1: Grouping prompt — now includes descriptions
# ---------------------------------------------------------------------------

GROUPING_SYSTEM_PROMPT = """You are a journey plan synthesiser for Accenture's Method One methodology platform. Your job is to take a list of methods from a Standard Approach and group them into thematic steps for a condensed journey plan, tailored to the user's specific engagement.

You will receive:
1. A user request describing their engagement
2. The Standard Approach name and summary
3. A list of methods with their step numbers, names, descriptions, and phase

You must output a JSON object with two fields:
- "groups": an array of thematic groups, each containing the step numbers it covers
- "excluded": an array of methods intentionally excluded because they are not relevant to this specific engagement

Rules:
1. No more than 5 phases. You may rename, merge, or restructure the raw phases.
2. No more than 8 steps per phase.
3. Each step should group related methods thematically (e.g., all testing methods together, all governance methods together).
4. Roll all governance/engagement management methods into a single "Engagement Management & Governance" step per phase (always the last step in each phase).
5. Every method must appear in exactly one group OR in the excluded list. No method may be unaccounted for.
6. Only exclude methods that are genuinely not relevant to the user's stated engagement. If in doubt, include them.
7. If the raw plan has a single phase with many methods, split into logical sub-phases (e.g., Design → Build → Test → Deploy).

Output ONLY valid JSON, no markdown code blocks."""


GROUPING_OUTPUT_SCHEMA = """{
  "groups": [
    {
      "phase": "Phase 1: Discovery & Strategy",
      "stepName": "Assessment & Readiness",
      "methodsCovered": [1, 2, 3]
    }
  ],
  "excluded": [
    {
      "stepNumber": 45,
      "stepName": "Method Name",
      "reason": "Not relevant — this engagement does not involve talent management"
    }
  ]
}"""


def build_grouping_prompt_with_descriptions(case: dict, raw_plan: list[dict]) -> str:
    """Build the grouping prompt with method names AND descriptions."""
    method_lines = []
    for s in raw_plan:
        desc = s.get("stepDescription", "")
        method_lines.append(
            f"  {s['stepNumber']:3d}. [{s['phase']}] {s['stepName']}\n"
            f"       {desc}"
        )
    method_list = "\n".join(method_lines)

    return f"""## User Request
{case["query"]}

## Standard Approach
{case["sa_name"]}: {case["sa_summary"]}

## Methods ({len(raw_plan)} total)
{method_list}

## Output Format
{GROUPING_OUTPUT_SCHEMA}"""


def build_grouping_prompt_names_only(case: dict, raw_plan: list[dict]) -> str:
    """Build the grouping prompt with method names only (for comparison)."""
    method_list = "\n".join(
        f"  {s['stepNumber']:3d}. [{s['phase']}] {s['stepName']}"
        for s in raw_plan
    )
    return f"""## User Request
{case["query"]}

## Standard Approach
{case["sa_name"]}: {case["sa_summary"]}

## Methods ({len(raw_plan)} total)
{method_list}

## Output Format
{GROUPING_OUTPUT_SCHEMA}"""


# ---------------------------------------------------------------------------
# Step 3: Description prompt
# ---------------------------------------------------------------------------

DESCRIPTION_SYSTEM_PROMPT = """You are writing step descriptions for a condensed journey plan tailored to a specific client engagement. For each step, you receive the step name, the methods it covers, and the full list of available assets with their descriptions.

Your task:
1. Read the full asset list to understand what tooling is available for this step.
2. Select the 3-5 assets most relevant to the user's specific engagement — not the first ones listed, but the ones whose descriptions best align with the user's stated goals. Prefer tools and platforms over training materials.
3. Write a description as a single block of text with three clearly separated paragraphs.

Paragraph 1 — SCOPE: 2-3 sentences on what this step involves. Cover the key activities and scope of work, grounded in the user's engagement context.

Paragraph 2 — TOOLING: 1-2 sentences on the available tooling. Start with the total asset count and type breakdown (e.g., "Supported by 60 assets across tools, training, and frameworks, including..."). Name the 3-5 assets you selected, briefly noting what each provides based on its description. Only name assets that appear in the provided list — never invent or assume asset names.

Paragraph 3 — OUTCOME: 1 sentence stating the concrete deliverable or outcome the user will have at the end of this step.

Guidelines:
- Separate each paragraph with a single blank line.
- Do NOT include labels like "Scope:", "Tooling:", or "Outcome:" — just write the paragraphs.
- Total length: 80-150 words.
- Output ONLY the description text, nothing else."""


def build_description_prompt(step_name, method_names, assets_by_type, user_query):
    """Build description prompt with full asset names and descriptions."""
    methods_str = ", ".join(method_names)
    asset_sections = []
    total_assets = 0
    for pill_type, cards in assets_by_type.items():
        if not cards:
            continue
        total_assets += len(cards)
        lines = [f"  {pill_type} ({len(cards)}):"]
        for card in cards:
            desc = card.get("description", "")
            if desc:
                lines.append(f"    - {card['name']}: {desc}")
            else:
                lines.append(f"    - {card['name']}")
        asset_sections.append("\n".join(lines))
    assets_str = "\n".join(asset_sections) if asset_sections else "  (no assets)"
    return f"""User's engagement: {user_query}

Step: {step_name}
Methods covered: {methods_str}

Available assets ({total_assets} total):
{assets_str}"""


# ---------------------------------------------------------------------------
# Assembly + LLM client (unchanged from test_split_approach.py)
# ---------------------------------------------------------------------------

def assemble_step(group, raw_plan):
    raw_by_num = {s["stepNumber"]: s for s in raw_plan}
    method_names = []
    assets = {}
    seen_names = {}
    for raw_num in group["methodsCovered"]:
        raw_step = raw_by_num.get(raw_num)
        if not raw_step:
            continue
        method_names.append(raw_step["stepName"])
        for pill_type, cards in raw_step.get("assets", {}).items():
            if pill_type not in seen_names:
                seen_names[pill_type] = set()
                assets[pill_type] = []
            for card in cards:
                if card["name"] not in seen_names[pill_type]:
                    seen_names[pill_type].add(card["name"])
                    assets[pill_type].append(card)
    step = {
        "phase": group["phase"],
        "stepName": group["stepName"],
        "methodsCovered": group["methodsCovered"],
        "methodNames": method_names,
    }
    if assets:
        step["assets"] = assets
        step["asset_summary"] = {
            "total": sum(len(c) for c in assets.values()),
            "by_type": {pt: len(c) for pt, c in assets.items()},
        }
    return step


def call_openai(system_prompt, user_prompt, temperature=0.2, max_tokens=4000):
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {OPENAI_KEY}"},
        json={
            "model": "gpt-4o",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def extract_json_obj(text):
    text = re.sub(r"^```(?:json)?\s*\n?", "", text)
    text = re.sub(r"\n?```\s*$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return None
    return None


# ---------------------------------------------------------------------------
# Test cases — same as before
# ---------------------------------------------------------------------------

TEST_CASES = [
    {
        "slug": "sap-core",
        "query": "We need a full SAP S/4HANA greenfield implementation covering finance, supply chain, and HR, replacing three legacy ERPs across 40 countries",
        "sa_name": "SAP Core",
        "sa_summary": "SAP Core delivers traditional and compressed SAP transformation programs. It covers Discover & Envision, Design & Implement, and Run & Evolve phases with SAP best practices and Accenture tools.",
        "label": "SAP Core (broad)",
    },
    {
        "slug": "sap-core",
        "query": "We need help with SAP testing and go-live planning only — design and build are already complete",
        "sa_name": "SAP Core",
        "sa_summary": "SAP Core delivers traditional and compressed SAP transformation programs. It covers Discover & Envision, Design & Implement, and Run & Evolve phases with SAP best practices and Accenture tools.",
        "label": "SAP Core (narrow — testing only)",
    },
    {
        "slug": "generative-ai-agent-delivery",
        "query": "We want to build autonomous AI agents to automate claims processing and customer service for our insurance business",
        "sa_name": "Generative AI Agent Delivery",
        "sa_summary": "Generative AI Agent Delivery provides a structured approach for implementing Agentic AI systems covering assessment, experimentation, architecture, build, and deployment of autonomous agents.",
        "label": "GenAI Agent (standard)",
    },
    {
        "slug": "application-managed-services",
        "query": "We need ongoing application management and L2/L3 support for our SAP and Salesforce portfolio after a recent go-live",
        "sa_name": "Application Managed Services",
        "sa_summary": "Application Managed Services provides a structured approach for ongoing management, support, and continuous improvement of enterprise application portfolios including incident handling and service management.",
        "label": "App Managed Services (post go-live)",
    },
]


# ---------------------------------------------------------------------------
# Main — runs both variants and compares
# ---------------------------------------------------------------------------

def run_grouping(label, system_prompt, user_prompt, raw_plan):
    """Run one grouping variant and return results."""
    raw_methods = set(s["stepNumber"] for s in raw_plan)
    prompt_tokens = int(len(user_prompt.split()) * 1.3)

    start = time.time()
    response = call_openai(system_prompt, user_prompt)
    elapsed = time.time() - start

    grouping = extract_json_obj(response)
    if grouping is None:
        return None, f"  ERROR: Could not parse JSON ({elapsed:.1f}s)"

    groups = grouping.get("groups", [])
    excluded = grouping.get("excluded", [])

    grouped_nums = set()
    for g in groups:
        grouped_nums.update(g["methodsCovered"])
    excluded_nums = set(e["stepNumber"] for e in excluded)
    missing = raw_methods - (grouped_nums | excluded_nums)

    return grouping, {
        "elapsed": elapsed,
        "prompt_tokens": prompt_tokens,
        "n_groups": len(groups),
        "n_phases": len(set(g["phase"] for g in groups)),
        "included": len(grouped_nums),
        "excluded": len(excluded_nums),
        "unaccounted": len(missing),
        "missing": sorted(missing),
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    comparison_rows = []

    for case in TEST_CASES:
        slug = case["slug"]
        label = case["label"]
        plan_path = PLANS_DIR / f"{slug}.json"
        if not plan_path.exists():
            print(f"SKIP: {slug}")
            continue

        raw_plan = json.loads(plan_path.read_text())
        total_raw_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in raw_plan)

        print(f"\n{'='*80}")
        print(f"{label} — {len(raw_plan)} methods")
        print(f"Query: {case['query']}")
        print(f"{'='*80}")

        # --- Variant A: Names only ---
        prompt_a = build_grouping_prompt_names_only(case, raw_plan)
        grouping_a, stats_a = run_grouping("names-only", GROUPING_SYSTEM_PROMPT, prompt_a, raw_plan)

        if isinstance(stats_a, str):
            print(f"  [Names only] {stats_a}")
        else:
            print(f"  [Names only]  ~{stats_a['prompt_tokens']} tok, {stats_a['elapsed']:.1f}s | "
                  f"{stats_a['n_groups']} steps, {stats_a['n_phases']} phases | "
                  f"included: {stats_a['included']}, excluded: {stats_a['excluded']}, "
                  f"unaccounted: {stats_a['unaccounted']}"
                  + (f" {stats_a['missing']}" if stats_a['missing'] else ""))

        time.sleep(1)

        # --- Variant B: With descriptions ---
        prompt_b = build_grouping_prompt_with_descriptions(case, raw_plan)
        grouping_b, stats_b = run_grouping("with-desc", GROUPING_SYSTEM_PROMPT, prompt_b, raw_plan)

        if isinstance(stats_b, str):
            print(f"  [With desc]   {stats_b}")
        else:
            print(f"  [With desc]   ~{stats_b['prompt_tokens']} tok, {stats_b['elapsed']:.1f}s | "
                  f"{stats_b['n_groups']} steps, {stats_b['n_phases']} phases | "
                  f"included: {stats_b['included']}, excluded: {stats_b['excluded']}, "
                  f"unaccounted: {stats_b['unaccounted']}"
                  + (f" {stats_b['missing']}" if stats_b['missing'] else ""))

        # Compare exclusions
        if grouping_a and grouping_b:
            excl_a = {e["stepNumber"] for e in grouping_a.get("excluded", [])}
            excl_b = {e["stepNumber"] for e in grouping_b.get("excluded", [])}
            only_a = excl_a - excl_b
            only_b = excl_b - excl_a

            if only_a or only_b:
                raw_by_num = {s["stepNumber"]: s["stepName"] for s in raw_plan}
                print(f"\n  Exclusion differences:")
                if only_a:
                    print(f"    Excluded by names-only but NOT with-desc:")
                    for n in sorted(only_a):
                        print(f"      {n}: {raw_by_num.get(n, '?')}")
                if only_b:
                    print(f"    Excluded by with-desc but NOT names-only:")
                    for n in sorted(only_b):
                        # Find reason from grouping_b
                        reason = next((e["reason"] for e in grouping_b["excluded"] if e["stepNumber"] == n), "?")
                        print(f"      {n}: {raw_by_num.get(n, '?')} — {reason}")
            else:
                print(f"\n  Exclusions identical between both variants")

        # Store comparison
        if not isinstance(stats_a, str) and not isinstance(stats_b, str):
            comparison_rows.append({
                "label": label,
                "methods": len(raw_plan),
                "names_only": stats_a,
                "with_desc": stats_b,
            })

        # --- Full pipeline with descriptions variant (Step 2 + 3) ---
        if grouping_b and not isinstance(stats_b, str):
            print(f"\n  [Full pipeline with descriptions variant]")
            groups = grouping_b["groups"]
            excluded = grouping_b.get("excluded", [])

            assembled_steps = []
            for i, group in enumerate(groups):
                step = assemble_step(group, raw_plan)
                step["stepNumber"] = i + 1
                assembled_steps.append(step)

            # Step 3: descriptions (full asset data)
            for step in assembled_steps:
                desc_prompt = build_description_prompt(
                    step["stepName"], step["methodNames"],
                    step.get("assets", {}), case["query"]
                )
                description = call_openai(DESCRIPTION_SYSTEM_PROMPT, desc_prompt, temperature=0.3, max_tokens=500)
                step["stepDescription"] = description.strip()
                time.sleep(0.3)

            # Print condensed plan
            for step in assembled_steps:
                n_methods = len(step["methodsCovered"])
                total_assets = step.get("asset_summary", {}).get("total", 0)
                print(f"    Step {step['stepNumber']}: {step['stepName']:<45s} | {n_methods:2d} methods, {total_assets:3d} assets")
                for para in step["stepDescription"].split("\n\n"):
                    print(f"      {para.strip()}")

            # Build and save final output
            total_included_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in assembled_steps)
            final_output = {
                "sa_name": case["sa_name"],
                "user_query": case["query"],
                "plan": [],
                "excluded_methods": excluded,
                "summary": {
                    "total_methods_in_sa": len(raw_plan),
                    "methods_included": stats_b["included"],
                    "methods_excluded": stats_b["excluded"],
                    "methods_unaccounted": stats_b["unaccounted"],
                    "condensed_steps": len(assembled_steps),
                    "total_assets_included": total_included_assets,
                    "total_assets_in_raw": total_raw_assets,
                },
            }
            for step in assembled_steps:
                plan_step = {
                    "phase": step["phase"],
                    "stepNumber": step["stepNumber"],
                    "stepName": step["stepName"],
                    "stepDescription": step["stepDescription"],
                    "methodsCovered": step["methodNames"],
                }
                if step.get("assets"):
                    plan_step["assets"] = step["assets"]
                    plan_step["asset_summary"] = step["asset_summary"]
                final_output["plan"].append(plan_step)

            safe_label = re.sub(r"[^a-zA-Z0-9_-]", "_", label)
            out_path = OUTPUT_DIR / f"{safe_label}.json"
            out_path.write_text(json.dumps(final_output, indent=2, ensure_ascii=False))
            print(f"\n    Saved: {out_path.name}")

        time.sleep(2)

    # --- Summary comparison table ---
    if comparison_rows:
        print(f"\n\n{'='*80}")
        print("COMPARISON: Names-Only vs With-Descriptions")
        print(f"{'='*80}")
        print(f"{'Test Case':<35s} | {'Variant':<12s} | {'Tokens':>6s} | {'Time':>5s} | {'Steps':>5s} | {'Incl':>4s} | {'Excl':>4s} | {'Lost':>4s}")
        print("-" * 95)
        for row in comparison_rows:
            for variant_key, variant_label in [("names_only", "names-only"), ("with_desc", "with-desc")]:
                s = row[variant_key]
                print(f"{row['label']:<35s} | {variant_label:<12s} | {s['prompt_tokens']:>6d} | {s['elapsed']:>4.1f}s | {s['n_groups']:>5d} | {s['included']:>4d} | {s['excluded']:>4d} | {s['unaccounted']:>4d}")

    print(f"\n\nOutputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
