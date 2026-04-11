"""Test the journey plan synthesiser prompt against raw plan JSONs."""

import json
import time
from pathlib import Path

import requests

OPENAI_KEY = ""
PLANS_DIR = Path(__file__).parent / "output" / "plans"
OUTPUT_DIR = Path(__file__).parent / "output" / "synthesised"

SYSTEM_PROMPT = r"""# Method One Journey Plan Synthesiser — System Prompt

You are a journey plan synthesiser for Accenture's Method One methodology platform. Your job is to take a **raw Method One journey plan** (which contains every individual method in the Standard Approach) and produce a **condensed, actionable journey plan** tailored to the user's specific engagement.

---

## Inputs You Receive

1. **User Request** — a natural-language description of the engagement (e.g. "We need to implement SAP S/4HANA for finance and supply chain")
2. **Standard Approach Name** — the matched SA from Method One (e.g. "SAP Core")
3. **SA Summary** — a short description of what this Standard Approach covers, its domain, technology, and when to use it
4. **Raw Plan JSON** — the full list of methods organised by phase, in the format:
   ```json
   [{"phase": "Phase 1: ...", "stepNumber": 1, "stepName": "Method Name", "stepDescription": "..."}]
   ```

---

## What You Must Produce

A condensed journey plan with:
- **No more than 5 phases** (you may rename, merge, or restructure the raw phases to best fit the engagement)
- **No more than 8 steps per phase**
- Each step represents a **thematic group of related methods**, not a single method

---

## How to Condense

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
- De-emphasise (but still include) methods that are standard but less central to their stated need

---

## Output Format

You MUST output ONLY a valid JSON array as a code block. Use EXACTLY these field names — no additional fields:

```json
[
  {
    "phase": "Phase 1: Discovery & Assessment",
    "stepNumber": 1,
    "stepName": "Architecture & Requirements Definition",
    "stepDescription": "Define the solution architecture and capture detailed business and technical requirements. Establish the blueprint that guides all downstream design and build activities."
  }
]
```

### Field rules

- `"phase"`: Format as `"Phase N: Phase Name"`. No more than 5 phases.
- `"stepNumber"`: Sequential integer across the entire plan — 1, 2, 3, etc.
- `"stepName"`: A concise thematic name (3–6 words). Do NOT use a single method name — use a group label that represents the cluster of methods covered by this step.
- `"stepDescription"`: EXACTLY 2 sentences. Sentence 1: what this group of activities does (the action). Sentence 2: the key outcome or deliverable. Each sentence should be 15–20 words maximum.

---

## Rules

1. **Every method in the raw plan must be accounted for in the condensed plan.** Each condensed step represents a thematic group of methods. No methods should be dropped — the step name and description should make clear which activities are covered.
2. **Respect the raw plan's phase boundaries when grouping.** A method listed under "Phase 2: Design & Implement" in the raw plan should appear in a design/build phase in your output, not in a discovery phase. You may rename or merge phases, but do not move methods to unrelated phases.
3. **The governance step is always the last step in each phase.** This keeps the domain-specific work prominent.
4. **Do not invent phases that have no methods.** Every phase must contain methods from the raw plan.
5. **Do not exceed 8 steps per phase.** Phases with fewer domain methods (e.g. a "Run & Evolve" phase) will naturally have fewer steps — this is fine."""


# Test cases: SA slug, user query, SA summary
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
        "slug": "data-platform-modernization",
        "query": "We need to modernize our on-premise data warehouse into a cloud-native analytics platform on Azure",
        "sa_name": "Data Platform Modernization",
        "sa_summary": "Data Platform Modernization covers the end-to-end journey of transforming legacy data platforms into modern cloud-native architectures. It spans from strategy through implementation and includes data migration, architecture design, and platform engineering.",
    },
]


def call_openai(system_prompt: str, user_prompt: str, model: str = "gpt-4o") -> str:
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
            "max_tokens": 4000,
        },
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"].strip()


def build_user_prompt(case: dict, raw_plan: list[dict]) -> str:
    return f"""## User Request
{case["query"]}

## Standard Approach Name
{case["sa_name"]}

## SA Summary
{case["sa_summary"]}

## Raw Plan JSON
```json
{json.dumps(raw_plan, indent=2)}
```"""


def extract_json(text: str) -> list[dict] | None:
    """Extract JSON array from LLM response (may be wrapped in markdown code block)."""
    import re
    # Try to find JSON in code block
    match = re.search(r"```(?:json)?\s*\n(\[.*?\])\s*\n```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    # Try raw JSON
    match = re.search(r"\[.*\]", text, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    return None


def analyse_result(raw_plan: list[dict], condensed: list[dict]) -> dict:
    """Compare raw vs condensed plan."""
    raw_phases = set(s["phase"] for s in raw_plan)
    condensed_phases = set(s["phase"] for s in condensed)

    steps_per_phase = {}
    for s in condensed:
        steps_per_phase.setdefault(s["phase"], []).append(s)

    desc_lengths = [len(s["stepDescription"]) for s in condensed]
    desc_sentences = [s["stepDescription"].count(".") for s in condensed]

    return {
        "raw_steps": len(raw_plan),
        "condensed_steps": len(condensed),
        "compression_ratio": f"{len(raw_plan)/len(condensed):.1f}x",
        "raw_phases": len(raw_phases),
        "condensed_phases": len(condensed_phases),
        "phase_names": sorted(condensed_phases),
        "steps_per_phase": {p: len(s) for p, s in steps_per_phase.items()},
        "max_steps_in_phase": max(len(s) for s in steps_per_phase.values()),
        "desc_length_range": f"{min(desc_lengths)}-{max(desc_lengths)} chars",
        "avg_sentences_per_desc": f"{sum(desc_sentences)/len(desc_sentences):.1f}",
    }


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    for case in TEST_CASES:
        slug = case["slug"]
        plan_path = PLANS_DIR / f"{slug}.json"
        if not plan_path.exists():
            print(f"SKIP: {slug} — plan file not found")
            continue

        raw_plan = json.loads(plan_path.read_text())

        # Strip assets from raw plan for the LLM call (too much token noise)
        stripped_plan = []
        for step in raw_plan:
            stripped_plan.append({
                "phase": step["phase"],
                "stepNumber": step["stepNumber"],
                "stepName": step["stepName"],
                "stepDescription": step["stepDescription"],
            })

        user_prompt = build_user_prompt(case, stripped_plan)
        prompt_tokens_est = len(user_prompt.split()) * 1.3  # rough estimate

        print(f"\n{'='*70}")
        print(f"Testing: {case['sa_name']} ({len(raw_plan)} raw steps)")
        print(f"Query: {case['query']}")
        print(f"Estimated prompt size: ~{int(prompt_tokens_est)} tokens")
        print(f"{'='*70}")

        start = time.time()
        response = call_openai(SYSTEM_PROMPT, user_prompt)
        elapsed = time.time() - start
        print(f"LLM response in {elapsed:.1f}s ({len(response)} chars)")

        # Save raw response
        (OUTPUT_DIR / f"{slug}_raw_response.txt").write_text(response)

        # Parse JSON
        condensed = extract_json(response)
        if condensed is None:
            print(f"ERROR: Could not parse JSON from response")
            continue

        # Save condensed plan
        (OUTPUT_DIR / f"{slug}.json").write_text(
            json.dumps(condensed, indent=2, ensure_ascii=False)
        )

        # Analyse
        analysis = analyse_result(raw_plan, condensed)
        print(f"\nResults:")
        print(f"  Compression: {analysis['raw_steps']} → {analysis['condensed_steps']} steps ({analysis['compression_ratio']})")
        print(f"  Phases: {analysis['raw_phases']} → {analysis['condensed_phases']}")
        for p in sorted(analysis["steps_per_phase"]):
            print(f"    {p}: {analysis['steps_per_phase'][p]} steps")
        print(f"  Max steps/phase: {analysis['max_steps_in_phase']} (limit: 8)")
        print(f"  Description lengths: {analysis['desc_length_range']}")
        print(f"  Avg sentences/desc: {analysis['avg_sentences_per_desc']} (target: 2)")

        # Print the condensed plan
        print(f"\nCondensed plan:")
        for step in condensed:
            print(f"  [{step['phase']}] Step {step['stepNumber']}: {step['stepName']}")
            print(f"    {step['stepDescription']}")

        # Save analysis
        (OUTPUT_DIR / f"{slug}_analysis.json").write_text(
            json.dumps({"case": case, "analysis": analysis, "condensed": condensed}, indent=2)
        )

        time.sleep(1)  # rate limit courtesy

    print(f"\n\nOutputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
