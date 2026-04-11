"""Test asset incorporation approaches for the journey plan synthesiser."""

import json
import re
import time
from pathlib import Path

import requests

OPENAI_KEY = ""
PLANS_DIR = Path(__file__).parent / "output" / "plans"
OUTPUT_DIR = Path(__file__).parent / "output" / "synthesised_assets"

# ---------------------------------------------------------------------------
# Shared prompt sections
# ---------------------------------------------------------------------------

CONDENSATION_RULES = r"""## How to Condense

The raw plan may contain far too many individual methods. You must group them intelligently.

### Step 1: Separate governance from domain methods

A large proportion of methods in every SA are **governance and engagement management** activities that repeat across phases. These include methods like:
- Define/Govern Quality Management
- Define/Govern Engagement Financials, Scope & Work, Releases
- Define/Govern Risks, Issues, Actions, Decisions, Assumptions & Defects
- Define/Govern Talent Demand & Fulfillment
- Direct Engagement, Direct Portfolio of Initiatives
- Measure Value Realization
- Deploy/Support Engagement Management Tools
- Negotiate Commercial Agreement
- Close Engagement

**Roll all governance methods into a single step per phase** called something like "Engagement Management & Governance". The step description should summarise what governance activities are covered in that phase (e.g. defining vs. governing).

### Step 2: Group domain methods thematically

The remaining domain-specific methods cluster naturally into themes. Common groupings include:

| Theme | Typical methods |
|-------|----------------|
| Assessment & Discovery | Conduct Assessment, Evaluate current state |
| Strategy & Roadmap | Define Transformation Ambition, Define Roadmaps, Define North Star |
| Requirements & Architecture | Define Requirements, Define/Design Architecture Blueprint |
| Design | Design Business Processes, Design User Experience, Design Application |
| Build & Configuration | Configure Packaged Software, Build Components, Establish Environments |
| Testing & Quality Assurance | Plan Testing, Functional/Technology/Security/Acceptance Testing |
| Data Migration | Plan/Design/Build/Test/Execute Data Migration |
| Go-Live & Transition | Plan Go-Live, Technical/Business Go-Live, Hypercare, Warranty |
| Change, Learning & Talent | Define/Design/Develop/Deliver Change/Learning/Talent/Leadership Journeys |
| Service Management | Manage Incidents, Problems, Service Requests, Events, Configuration (for managed services SAs) |

Not all themes apply to every SA or every phase. Use only those that are present in the raw plan. You may create different thematic groups if the methods warrant it — these are guidelines, not rigid categories.

If a group has only 1 method, merge it with the nearest related group rather than creating a single-method step.

### Step 3: Structure into phases

- If the raw plan has 5 or fewer phases, keep the phase structure and names
- If the raw plan has a single phase, you may split into logical sub-phases based on the natural flow (e.g. Discovery/Planning → Design/Build → Test/Deploy)
- If the raw plan has more than 5 phases, merge related phases to stay within the limit
- Phase names should be clear and engagement-appropriate

### Step 4: Contextualise to the user's request

- Adapt step descriptions to reference the user's specific context (technology, industry, objectives)
- Emphasise methods that are most relevant to what the user described
- De-emphasise (but still include) methods that are standard but less central to their stated need"""

COMMON_RULES = r"""## Rules

1. **Every method in the raw plan must be accounted for in the condensed plan.** Each condensed step represents a thematic group of methods. No methods should be dropped — the step name and description should make clear which activities are covered.
2. **Respect the raw plan's phase boundaries when grouping.** A method listed under "Phase 2: Design & Implement" in the raw plan should appear in a design/build phase in your output, not in a discovery phase. You may rename or merge phases, but do not move methods to unrelated phases.
3. **The governance step is always the last step in each phase.** This keeps the domain-specific work prominent.
4. **Do not invent phases that have no methods.** Every phase must contain methods from the raw plan.
5. **Do not exceed 8 steps per phase.** Phases with fewer domain methods (e.g. a "Run & Evolve" phase) will naturally have fewer steps — this is fine."""


# ---------------------------------------------------------------------------
# Approach A: Base prompt (with methodsCovered)
# Used by approaches 1 (flat union), 2 (method-grouped), 4 (drill-down)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_BASE = f"""# Method One Journey Plan Synthesiser — System Prompt

You are a journey plan synthesiser for Accenture's Method One methodology platform. Your job is to take a **raw Method One journey plan** (which contains every individual method in the Standard Approach) and produce a **condensed, actionable journey plan** tailored to the user's specific engagement.

---

## Inputs You Receive

1. **User Request** — a natural-language description of the engagement
2. **Standard Approach Name** — the matched SA from Method One
3. **SA Summary** — a short description of what this Standard Approach covers
4. **Raw Plan JSON** — the full list of methods organised by phase

---

## What You Must Produce

A condensed journey plan with:
- **No more than 5 phases** (you may rename, merge, or restructure the raw phases to best fit the engagement)
- **No more than 8 steps per phase**
- Each step represents a **thematic group of related methods**, not a single method

---

{CONDENSATION_RULES}

---

## Output Format

You MUST output ONLY a valid JSON array. Use EXACTLY these field names — no additional fields:

```json
[
  {{
    "phase": "Phase 1: Discovery & Assessment",
    "stepNumber": 1,
    "stepName": "Architecture & Requirements Definition",
    "stepDescription": "Define the solution architecture and capture detailed business and technical requirements. Establish the blueprint that guides all downstream design and build activities.",
    "methodsCovered": [1, 2, 3]
  }}
]
```

### Field rules

- `"phase"`: Format as `"Phase N: Phase Name"`. No more than 5 phases.
- `"stepNumber"`: Sequential integer across the entire plan — 1, 2, 3, etc.
- `"stepName"`: A concise thematic name (3–6 words). Do NOT use a single method name — use a group label.
- `"stepDescription"`: EXACTLY 2 sentences. Sentence 1: what this group of activities does. Sentence 2: the key outcome or deliverable. Each sentence should be 15–20 words maximum.
- `"methodsCovered"`: Array of stepNumber integers from the raw plan that this condensed step covers. EVERY raw stepNumber must appear in exactly one condensed step's methodsCovered array.

---

{COMMON_RULES}"""


# ---------------------------------------------------------------------------
# Approach B: Asset-aware prompt (LLM sees asset names, writes aware descriptions)
# ---------------------------------------------------------------------------

SYSTEM_PROMPT_ASSET_AWARE = f"""# Method One Journey Plan Synthesiser — System Prompt

You are a journey plan synthesiser for Accenture's Method One methodology platform. Your job is to take a **raw Method One journey plan** (which contains every individual method in the Standard Approach) and produce a **condensed, actionable journey plan** tailored to the user's specific engagement.

---

## Inputs You Receive

1. **User Request** — a natural-language description of the engagement
2. **Standard Approach Name** — the matched SA from Method One
3. **SA Summary** — a short description of what this Standard Approach covers
4. **Raw Plan JSON** — the full list of methods organised by phase, including asset summaries showing what tools, training, and resources support each method

---

## What You Must Produce

A condensed journey plan with:
- **No more than 5 phases**
- **No more than 8 steps per phase**
- Each step represents a **thematic group of related methods**, not a single method
- Step descriptions should reference the **key tools and assets** available for that group of activities, where relevant to the user's engagement

---

{CONDENSATION_RULES}

---

## Output Format

You MUST output ONLY a valid JSON array. Use EXACTLY these field names — no additional fields:

```json
[
  {{
    "phase": "Phase 1: Discovery & Assessment",
    "stepNumber": 1,
    "stepName": "Architecture & Requirements Definition",
    "stepDescription": "Define the solution architecture using myArchitecture and myNav, and capture detailed requirements. Establish the blueprint that guides all downstream design and build activities.",
    "methodsCovered": [1, 2, 3]
  }}
]
```

### Field rules

- `"phase"`: Format as `"Phase N: Phase Name"`. No more than 5 phases.
- `"stepNumber"`: Sequential integer across the entire plan — 1, 2, 3, etc.
- `"stepName"`: A concise thematic name (3–6 words). Do NOT use a single method name.
- `"stepDescription"`: EXACTLY 2 sentences. Sentence 1: what this group of activities does — **mention 1-2 key tools or assets by name** if they are directly relevant to the user's stated needs. Sentence 2: the key outcome or deliverable. Each sentence should be 15–20 words maximum.
- `"methodsCovered"`: Array of stepNumber integers from the raw plan that this condensed step covers. EVERY raw stepNumber must appear in exactly one condensed step's methodsCovered array.

---

{COMMON_RULES}

6. **When referencing tools/assets in descriptions**: Only name tools that genuinely support the described activity. Do not list tools just because they exist — mention the 1-2 most impactful ones for the user's specific engagement."""


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

TEST_CASES = [
    {
        "slug": "sap-core",
        "query": "We need to implement SAP S/4HANA for our finance and supply chain operations, replacing our legacy ERP",
        "sa_name": "SAP Core",
        "sa_summary": "SAP Core is for delivering traditional and compressed SAP transformation programs covering Discover & Envision, Design & Implement, and Run & Evolve phases. It applies SAP best practices with Accenture tools (myConcerto, myWizard, GenWizard) to architect a clean digital core.",
    },
    {
        "slug": "generative-ai-agent-delivery",
        "query": "We want to build autonomous AI agents to automate our claims processing and customer service workflows",
        "sa_name": "Generative AI Agent Delivery",
        "sa_summary": "Generative AI Agent Delivery provides a structured approach for implementing Agentic AI systems. It covers assessment, experimentation, architecture, build, and deployment of autonomous agents that enhance business process automation.",
    },
    {
        "slug": "application-managed-services",
        "query": "We need ongoing application management and support for our portfolio of enterprise applications after go-live",
        "sa_name": "Application Managed Services",
        "sa_summary": "Application Managed Services provides a structured approach for ongoing management, support, and continuous improvement of enterprise application portfolios. It covers service management, incident handling, and operational governance.",
    },
]


# ---------------------------------------------------------------------------
# LLM client
# ---------------------------------------------------------------------------

def call_openai(system_prompt: str, user_prompt: str, model: str = "gpt-4o", max_tokens: int = 4000) -> str:
    resp = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {OPENAI_KEY}",
        },
        json={
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        },
        timeout=120,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def extract_json(text: str) -> list[dict] | None:
    match = re.search(r"```(?:json)?\s*\n(\[.*?\])\s*\n```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    return None


# ---------------------------------------------------------------------------
# User prompt builders
# ---------------------------------------------------------------------------

def build_user_prompt_base(case: dict, raw_plan: list[dict]) -> str:
    """Strip assets from plan — base approach."""
    stripped = [
        {"phase": s["phase"], "stepNumber": s["stepNumber"],
         "stepName": s["stepName"], "stepDescription": s["stepDescription"]}
        for s in raw_plan
    ]
    return f"""## User Request
{case["query"]}

## Standard Approach Name
{case["sa_name"]}

## SA Summary
{case["sa_summary"]}

## Raw Plan JSON
```json
{json.dumps(stripped, indent=2)}
```"""


def build_user_prompt_asset_aware(case: dict, raw_plan: list[dict]) -> str:
    """Include asset names (not full cards) in the plan — asset-aware approach."""
    enriched = []
    for s in raw_plan:
        entry = {
            "phase": s["phase"],
            "stepNumber": s["stepNumber"],
            "stepName": s["stepName"],
            "stepDescription": s["stepDescription"],
        }
        if "assets" in s:
            # Include just asset names grouped by type — not full cards
            asset_names = {}
            for pill_type, cards in s["assets"].items():
                asset_names[pill_type] = [c["name"] for c in cards]
            entry["assetNames"] = asset_names
            entry["assetCount"] = s.get("asset_summary", {}).get("total", 0)
        enriched.append(entry)

    return f"""## User Request
{case["query"]}

## Standard Approach Name
{case["sa_name"]}

## SA Summary
{case["sa_summary"]}

## Raw Plan JSON (with asset names per method)
```json
{json.dumps(enriched, indent=2)}
```"""


# ---------------------------------------------------------------------------
# Post-processing: build asset structures from methodsCovered
# ---------------------------------------------------------------------------

def validate_coverage(raw_plan: list[dict], condensed: list[dict]) -> dict:
    """Check that every raw step is covered exactly once."""
    raw_nums = set(s["stepNumber"] for s in raw_plan)
    covered = []
    for cs in condensed:
        covered.extend(cs.get("methodsCovered", []))
    covered_set = set(covered)
    missing = raw_nums - covered_set
    duplicated = [n for n in covered if covered.count(n) > 1]
    extra = covered_set - raw_nums
    return {
        "raw_count": len(raw_nums),
        "covered_count": len(covered_set),
        "missing": sorted(missing),
        "duplicated": sorted(set(duplicated)),
        "extra": sorted(extra),
        "valid": len(missing) == 0 and len(duplicated) == 0 and len(extra) == 0,
    }


def build_approach1_flat_union(condensed: list[dict], raw_plan: list[dict]) -> list[dict]:
    """Approach 1: Flat union of assets per condensed step, deduped by name within each pill type."""
    raw_by_num = {s["stepNumber"]: s for s in raw_plan}
    result = []

    for cs in condensed:
        step = {
            "phase": cs["phase"],
            "stepNumber": cs["stepNumber"],
            "stepName": cs["stepName"],
            "stepDescription": cs["stepDescription"],
            "methodsCovered": cs.get("methodsCovered", []),
        }

        # Union assets across all covered methods
        seen_names: dict[str, set] = {}  # pill_type -> set of names
        assets: dict[str, list[dict]] = {}

        for raw_num in cs.get("methodsCovered", []):
            raw_step = raw_by_num.get(raw_num, {})
            for pill_type, cards in raw_step.get("assets", {}).items():
                if pill_type not in seen_names:
                    seen_names[pill_type] = set()
                    assets[pill_type] = []
                for card in cards:
                    if card["name"] not in seen_names[pill_type]:
                        seen_names[pill_type].add(card["name"])
                        assets[pill_type].append(card)

        if assets:
            step["assets"] = assets
            step["asset_summary"] = {
                "total": sum(len(cards) for cards in assets.values()),
                "by_type": {pt: len(cards) for pt, cards in assets.items()},
            }

        result.append(step)
    return result


def build_approach2_method_grouped(condensed: list[dict], raw_plan: list[dict]) -> list[dict]:
    """Approach 2: Assets grouped by source method within each condensed step."""
    raw_by_num = {s["stepNumber"]: s for s in raw_plan}
    result = []

    for cs in condensed:
        step = {
            "phase": cs["phase"],
            "stepNumber": cs["stepNumber"],
            "stepName": cs["stepName"],
            "stepDescription": cs["stepDescription"],
            "methodsCovered": cs.get("methodsCovered", []),
        }

        method_assets = {}
        total_assets = 0

        for raw_num in cs.get("methodsCovered", []):
            raw_step = raw_by_num.get(raw_num, {})
            if raw_step.get("assets"):
                method_assets[raw_step["stepName"]] = {
                    "assets": raw_step["assets"],
                    "asset_summary": raw_step.get("asset_summary", {}),
                }
                total_assets += raw_step.get("asset_summary", {}).get("total", 0)

        if method_assets:
            step["methodAssets"] = method_assets
            step["asset_summary"] = {
                "total": total_assets,
                "methods_with_assets": len(method_assets),
            }

        result.append(step)
    return result


def build_approach4_drilldown(condensed: list[dict], raw_plan: list[dict]) -> list[dict]:
    """Approach 4: Condensed step as overview, original methods nested underneath with full assets."""
    raw_by_num = {s["stepNumber"]: s for s in raw_plan}
    result = []

    for cs in condensed:
        step = {
            "phase": cs["phase"],
            "stepNumber": cs["stepNumber"],
            "stepName": cs["stepName"],
            "stepDescription": cs["stepDescription"],
        }

        methods = []
        total_assets = 0
        for raw_num in cs.get("methodsCovered", []):
            raw_step = raw_by_num.get(raw_num)
            if raw_step:
                methods.append(raw_step)
                total_assets += raw_step.get("asset_summary", {}).get("total", 0)

        step["methods"] = methods
        step["summary"] = {
            "method_count": len(methods),
            "total_assets": total_assets,
        }

        result.append(step)
    return result


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

def print_approach_stats(name: str, plan: list[dict]):
    """Print stats for a given approach output."""
    print(f"\n  --- {name} ---")
    for step in plan:
        step_name = step["stepName"]
        methods_covered = step.get("methodsCovered", step.get("summary", {}).get("method_count", "?"))

        if "asset_summary" in step:
            summary = step["asset_summary"]
            if "by_type" in summary:
                total = summary["total"]
                by_type = summary["by_type"]
                types_str = ", ".join(f"{t}: {c}" for t, c in sorted(by_type.items(), key=lambda x: -x[1]))
                print(f"  Step {step['stepNumber']}: {step_name:<40s} | {total:3d} assets ({types_str})")
            else:
                total = summary["total"]
                n_methods = summary.get("methods_with_assets", "?")
                print(f"  Step {step['stepNumber']}: {step_name:<40s} | {total:3d} assets across {n_methods} methods")
        elif "summary" in step:
            s = step["summary"]
            print(f"  Step {step['stepNumber']}: {step_name:<40s} | {s['method_count']} methods, {s['total_assets']} assets (drill-down)")
        else:
            print(f"  Step {step['stepNumber']}: {step_name:<40s} | no assets")


def compute_json_size(obj) -> int:
    """Return JSON string size in bytes."""
    return len(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for case in TEST_CASES:
        slug = case["slug"]
        plan_path = PLANS_DIR / f"{slug}.json"
        if not plan_path.exists():
            print(f"SKIP: {slug}")
            continue

        raw_plan = json.loads(plan_path.read_text())
        total_raw_assets = sum(s.get("asset_summary", {}).get("total", 0) for s in raw_plan)

        print(f"\n{'='*80}")
        print(f"{case['sa_name']} — {len(raw_plan)} methods, {total_raw_assets} total asset cards")
        print(f"Query: {case['query']}")
        print(f"{'='*80}")

        # ----- LLM Call A: Base prompt (no assets in input) -----
        print(f"\n[A] Base prompt (no assets in LLM input)...")
        prompt_a = build_user_prompt_base(case, raw_plan)
        start = time.time()
        response_a = call_openai(SYSTEM_PROMPT_BASE, prompt_a)
        elapsed_a = time.time() - start
        condensed_a = extract_json(response_a)
        if condensed_a is None:
            print(f"  ERROR: Could not parse JSON")
            continue
        print(f"  LLM: {elapsed_a:.1f}s, {len(condensed_a)} steps")

        # Validate coverage
        coverage_a = validate_coverage(raw_plan, condensed_a)
        missing_a = coverage_a["missing"]
        duped_a = coverage_a["duplicated"]
        print(f"  Coverage: {'VALID' if coverage_a['valid'] else 'INVALID'} — "
              f"{coverage_a['covered_count']}/{coverage_a['raw_count']} methods covered"
              + (f", missing: {missing_a}" if missing_a else "")
              + (f", duplicated: {duped_a}" if duped_a else ""))

        # Build approaches 1, 2, 4 from base LLM output
        approach1 = build_approach1_flat_union(condensed_a, raw_plan)
        approach2 = build_approach2_method_grouped(condensed_a, raw_plan)
        approach4 = build_approach4_drilldown(condensed_a, raw_plan)

        print_approach_stats("Approach 1: Flat Union (deduped by name)", approach1)
        print_approach_stats("Approach 2: Method-Grouped", approach2)
        print_approach_stats("Approach 4: Drill-Down (full methods nested)", approach4)

        time.sleep(1)

        # ----- LLM Call B: Asset-aware prompt -----
        print(f"\n[B] Asset-aware prompt (asset names in LLM input)...")
        prompt_b = build_user_prompt_asset_aware(case, raw_plan)
        prompt_b_tokens = len(prompt_b.split()) * 1.3
        print(f"  Estimated prompt: ~{int(prompt_b_tokens)} tokens")
        start = time.time()
        response_b = call_openai(SYSTEM_PROMPT_ASSET_AWARE, prompt_b, max_tokens=4000)
        elapsed_b = time.time() - start
        condensed_b = extract_json(response_b)
        if condensed_b is None:
            print(f"  ERROR: Could not parse JSON")
            continue
        print(f"  LLM: {elapsed_b:.1f}s, {len(condensed_b)} steps")

        coverage_b = validate_coverage(raw_plan, condensed_b)
        missing_b = coverage_b["missing"]
        duped_b = coverage_b["duplicated"]
        print(f"  Coverage: {'VALID' if coverage_b['valid'] else 'INVALID'} — "
              f"{coverage_b['covered_count']}/{coverage_b['raw_count']} methods covered"
              + (f", missing: {missing_b}" if missing_b else "")
              + (f", duplicated: {duped_b}" if duped_b else ""))

        # Build approach 3: asset-aware descriptions + flat union assets
        approach3 = build_approach1_flat_union(condensed_b, raw_plan)

        print_approach_stats("Approach 3: Asset-Aware Descriptions + Flat Union", approach3)

        # Show the asset-aware descriptions vs base descriptions
        print(f"\n  --- Description Comparison (Base vs Asset-Aware) ---")
        for sa, sb in zip(condensed_a, condensed_b):
            if sa["stepNumber"] == sb["stepNumber"]:
                print(f"  Step {sa['stepNumber']}: {sa['stepName']}")
                print(f"    Base:  {sa['stepDescription']}")
                print(f"    Asset: {sb['stepDescription']}")
                print()

        # ----- JSON size comparison -----
        print(f"\n  --- JSON Size Comparison ---")
        print(f"  Raw plan (with assets):        {compute_json_size(raw_plan):>8,} bytes")
        print(f"  Approach 1 (flat union):        {compute_json_size(approach1):>8,} bytes")
        print(f"  Approach 2 (method-grouped):    {compute_json_size(approach2):>8,} bytes")
        print(f"  Approach 3 (asset-aware + flat): {compute_json_size(approach3):>8,} bytes")
        print(f"  Approach 4 (drill-down):        {compute_json_size(approach4):>8,} bytes")

        # ----- Save all outputs -----
        case_dir = OUTPUT_DIR / slug
        case_dir.mkdir(parents=True, exist_ok=True)

        (case_dir / "base_condensed.json").write_text(json.dumps(condensed_a, indent=2))
        (case_dir / "asset_aware_condensed.json").write_text(json.dumps(condensed_b, indent=2))
        (case_dir / "approach1_flat_union.json").write_text(json.dumps(approach1, indent=2))
        (case_dir / "approach2_method_grouped.json").write_text(json.dumps(approach2, indent=2))
        (case_dir / "approach3_asset_aware.json").write_text(json.dumps(approach3, indent=2))
        (case_dir / "approach4_drilldown.json").write_text(json.dumps(approach4, indent=2))

        # Save coverage reports
        (case_dir / "coverage_base.json").write_text(json.dumps(coverage_a, indent=2))
        (case_dir / "coverage_asset_aware.json").write_text(json.dumps(coverage_b, indent=2))

        time.sleep(2)


if __name__ == "__main__":
    main()
