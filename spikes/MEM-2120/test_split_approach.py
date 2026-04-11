"""Test the split approach: LLM groups → programmatic assembly → LLM describes.

Step 1 (LLM): Group method names into thematic steps. Every method must be either
              grouped or explicitly excluded with a reason.
Step 2 (code): Assemble assets from raw plan data using the grouping.
Step 3 (LLM): Write asset-aware descriptions for each assembled step.
"""

import json
import re
import time
from pathlib import Path

import requests

OPENAI_KEY = ""
PLANS_DIR = Path(__file__).parent / "output" / "plans"
OUTPUT_DIR = Path(__file__).parent / "output" / "synthesised_split"


# ---------------------------------------------------------------------------
# Step 1: Grouping prompt — lightweight, focused on method names only
# ---------------------------------------------------------------------------

GROUPING_SYSTEM_PROMPT = """You are a journey plan synthesiser for Accenture's Method One methodology platform. Your job is to take a list of method names from a Standard Approach and group them into thematic steps for a condensed journey plan, tailored to the user's specific engagement.

You will receive:
1. A user request describing their engagement
2. The Standard Approach name and summary
3. A list of methods with their step numbers, names, and phase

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


def build_grouping_prompt(case: dict, raw_plan: list[dict]) -> str:
    """Build a lightweight prompt with just method names and phases."""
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
# Step 3: Description prompt — per-step, asset-aware
# ---------------------------------------------------------------------------

DESCRIPTION_SYSTEM_PROMPT = """You are writing step descriptions for a condensed journey plan. For each step, you receive the step name, the methods it covers, and the key assets (tools, training, accelerators) available.

Write EXACTLY 2 sentences:
- Sentence 1: What this group of activities does, mentioning 1-2 key tools/assets by name if directly relevant to the user's engagement.
- Sentence 2: The key outcome or deliverable.

Each sentence should be 15-25 words. Output ONLY the 2-sentence description, nothing else."""


def build_description_prompt(
    step_name: str,
    method_names: list[str],
    asset_names: dict[str, list[str]],
    user_query: str,
) -> str:
    """Build a focused prompt for writing one step description."""
    methods_str = ", ".join(method_names)

    asset_lines = []
    for pill_type, names in asset_names.items():
        if names:
            sample = names[:5]
            suffix = f" (+{len(names) - 5} more)" if len(names) > 5 else ""
            asset_lines.append(f"  {pill_type}: {', '.join(sample)}{suffix}")
    assets_str = "\n".join(asset_lines) if asset_lines else "  (no assets)"

    return f"""User's engagement: {user_query}

Step: {step_name}
Methods covered: {methods_str}
Available assets:
{assets_str}"""


# ---------------------------------------------------------------------------
# Step 2: Programmatic assembly
# ---------------------------------------------------------------------------

def assemble_step(group: dict, raw_plan: list[dict]) -> dict:
    """Assemble a condensed step from a grouping, merging all assets."""
    raw_by_num = {s["stepNumber"]: s for s in raw_plan}

    method_names = []
    assets: dict[str, list[dict]] = {}
    seen_names: dict[str, set] = {}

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


# ---------------------------------------------------------------------------
# LLM client
# ---------------------------------------------------------------------------

def call_openai(system_prompt: str, user_prompt: str, temperature: float = 0.2, max_tokens: int = 4000) -> str:
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENAI_KEY}",
        },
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


def extract_json_obj(text: str) -> dict | None:
    """Extract a JSON object from LLM response."""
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
# Test cases — varied synthetic prompts
# ---------------------------------------------------------------------------

TEST_CASES = [
    # Broad engagement — should include most methods
    {
        "slug": "sap-core",
        "query": "We need a full SAP S/4HANA greenfield implementation covering finance, supply chain, and HR, replacing three legacy ERPs across 40 countries",
        "sa_name": "SAP Core",
        "sa_summary": "SAP Core delivers traditional and compressed SAP transformation programs. It covers Discover & Envision, Design & Implement, and Run & Evolve phases with SAP best practices and Accenture tools.",
        "label": "SAP Core (broad)",
    },
    # Narrow scope — should exclude many methods
    {
        "slug": "sap-core",
        "query": "We need help with SAP testing and go-live planning only — design and build are already complete",
        "sa_name": "SAP Core",
        "sa_summary": "SAP Core delivers traditional and compressed SAP transformation programs. It covers Discover & Envision, Design & Implement, and Run & Evolve phases with SAP best practices and Accenture tools.",
        "label": "SAP Core (narrow — testing only)",
    },
    # Standard scope
    {
        "slug": "generative-ai-agent-delivery",
        "query": "We want to build autonomous AI agents to automate claims processing and customer service for our insurance business",
        "sa_name": "Generative AI Agent Delivery",
        "sa_summary": "Generative AI Agent Delivery provides a structured approach for implementing Agentic AI systems covering assessment, experimentation, architecture, build, and deployment of autonomous agents.",
        "label": "GenAI Agent (standard)",
    },
    # Managed services — large plan, service-oriented
    {
        "slug": "application-managed-services",
        "query": "We need ongoing application management and L2/L3 support for our SAP and Salesforce portfolio after a recent go-live",
        "sa_name": "Application Managed Services",
        "sa_summary": "Application Managed Services provides a structured approach for ongoing management, support, and continuous improvement of enterprise application portfolios including incident handling and service management.",
        "label": "App Managed Services (post go-live)",
    },
]


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for case in TEST_CASES:
        slug = case["slug"]
        label = case["label"]
        plan_path = PLANS_DIR / f"{slug}.json"
        if not plan_path.exists():
            print(f"SKIP: {slug}")
            continue

        raw_plan = json.loads(plan_path.read_text())
        total_raw_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in raw_plan)
        raw_methods = set(s["stepNumber"] for s in raw_plan)

        print(f"\n{'='*80}")
        print(f"{label}")
        print(f"  {len(raw_plan)} methods, {total_raw_assets} asset cards")
        print(f"  Query: {case['query']}")
        print(f"{'='*80}")

        # ---- STEP 1: LLM grouping ----
        print(f"\n[Step 1] Grouping methods...")
        grouping_prompt = build_grouping_prompt(case, raw_plan)
        prompt_tokens_est = len(grouping_prompt.split()) * 1.3
        print(f"  Prompt: ~{int(prompt_tokens_est)} tokens")

        start = time.time()
        grouping_response = call_openai(GROUPING_SYSTEM_PROMPT, grouping_prompt)
        elapsed = time.time() - start
        print(f"  LLM: {elapsed:.1f}s")

        grouping = extract_json_obj(grouping_response)
        if grouping is None:
            print(f"  ERROR: Could not parse grouping JSON")
            # Save raw response for debugging
            safe_label = label.replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "")
            (OUTPUT_DIR / f"{safe_label}_grouping_raw.txt").write_text(grouping_response)
            continue

        groups = grouping.get("groups", [])
        excluded = grouping.get("excluded", [])

        # Validate: every method accounted for
        grouped_nums = set()
        for g in groups:
            grouped_nums.update(g["methodsCovered"])
        excluded_nums = set(e["stepNumber"] for e in excluded)
        all_accounted = grouped_nums | excluded_nums
        missing = raw_methods - all_accounted
        overlap = grouped_nums & excluded_nums

        print(f"  Groups: {len(groups)} steps across {len(set(g['phase'] for g in groups))} phases")
        print(f"  Included: {len(grouped_nums)} methods | Excluded: {len(excluded_nums)} methods")
        if missing:
            print(f"  UNACCOUNTED: {sorted(missing)} ({len(missing)} methods lost)")
        if overlap:
            print(f"  OVERLAP (in both group and excluded): {sorted(overlap)}")

        # Show exclusions
        if excluded:
            print(f"\n  Excluded methods:")
            for e in excluded:
                print(f"    Step {e['stepNumber']}: {e['stepName']}")
                print(f"      Reason: {e['reason']}")

        # ---- STEP 2: Programmatic assembly ----
        print(f"\n[Step 2] Assembling assets...")
        assembled_steps = []
        for i, group in enumerate(groups):
            step = assemble_step(group, raw_plan)
            step["stepNumber"] = i + 1
            assembled_steps.append(step)

        total_included_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in assembled_steps)
        print(f"  Assembled {len(assembled_steps)} steps with {total_included_assets} unique asset cards")

        for step in assembled_steps:
            n_methods = len(step["methodsCovered"])
            total = step.get("asset_summary", {}).get("total", 0)
            by_type = step.get("asset_summary", {}).get("by_type", {})
            types_str = ", ".join(f"{t}: {c}" for t, c in sorted(by_type.items(), key=lambda x: -x[1])[:4])
            if len(by_type) > 4:
                types_str += f" +{len(by_type)-4} more"
            print(f"    Step {step['stepNumber']}: {step['stepName']:<45s} | {n_methods:2d} methods, {total:3d} assets ({types_str})")

        # ---- STEP 3: LLM descriptions ----
        print(f"\n[Step 3] Writing asset-aware descriptions...")
        for step in assembled_steps:
            asset_names = {}
            for pill_type, cards in step.get("assets", {}).items():
                asset_names[pill_type] = [c["name"] for c in cards]

            desc_prompt = build_description_prompt(
                step["stepName"],
                step["methodNames"],
                asset_names,
                case["query"],
            )
            description = call_openai(
                DESCRIPTION_SYSTEM_PROMPT,
                desc_prompt,
                temperature=0.3,
                max_tokens=200,
            )
            step["stepDescription"] = description
            print(f"    Step {step['stepNumber']}: {step['stepName']}")
            print(f"      {description}")
            time.sleep(0.3)

        # ---- Build final output JSON ----
        final_output = {
            "sa_name": case["sa_name"],
            "user_query": case["query"],
            "plan": [],
            "excluded_methods": excluded,
            "summary": {
                "total_methods_in_sa": len(raw_plan),
                "methods_included": len(grouped_nums),
                "methods_excluded": len(excluded_nums),
                "methods_unaccounted": len(missing),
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

        # Save
        safe_label = label.replace(" ", "_").replace("/", "-").replace("(", "").replace(")", "").replace("—", "-")
        out_path = OUTPUT_DIR / f"{safe_label}.json"
        out_path.write_text(json.dumps(final_output, indent=2, ensure_ascii=False))

        size = len(json.dumps(final_output, ensure_ascii=False).encode("utf-8"))
        raw_size = len(json.dumps(raw_plan, ensure_ascii=False).encode("utf-8"))
        print(f"\n  Output: {out_path.name} ({size:,} bytes, vs raw {raw_size:,} bytes)")

        time.sleep(2)

    print(f"\n\nAll outputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
