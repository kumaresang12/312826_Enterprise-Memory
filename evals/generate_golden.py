"""
Generate rigorous golden evaluation datasets for method1 and ARC corpora.

Each document/companion gets queries across 7 diversity categories that mimic
real user behaviour and stress-test retrieval beyond simple semantic similarity:

  1. short_phrase   — 2-5 word keyword-style search (how users often start)
  2. natural_question — full natural-language question (common UX pattern)
  3. synonym        — reworded using alternative terminology / paraphrasing
  4. combination    — combines multiple distinct ideas from the document
  5. jargon         — domain/industry-specific technical language
  6. user_intent    — framed as "we need to…" / "how do I…" business outcome
  7. adversarial    — oblique angle; describes a symptom or adjacent concept,
                      NOT the solution — harder semantic match

Method1: 7 categories × 27 docs = ~189 queries
ARC:     3 categories × 147 companions = ~441 queries
         (short_phrase, natural_question, adversarial — widest coverage for
          the large corpus; other categories available via --arc-categories)

Multi-relevant-doc support for ARC: companions that share journey + overlapping
industries/services are automatically added to each other's relevant_docs when
the query category is broad enough to match them (short_phrase, synonym, user_intent).

Output JSONL line format:
    {
      "qid": "arc_042_natural_question",
      "query": "...",
      "relevant_docs": ["supply-chain-transformation", "autonomous-supply-chain"],
      "corpus": "arc",
      "category": "natural_question"
    }

Usage:
    python evals/generate_golden.py --corpus all
    python evals/generate_golden.py --corpus arc --arc-categories natural_question adversarial
    python evals/generate_golden.py --corpus method1 --model gpt-4o
    python evals/generate_golden.py --corpus all --dry-run
"""

import argparse
import json
import logging
import os
import sys
import time
from collections import defaultdict
from pathlib import Path

import requests
from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))
load_dotenv()

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ── Config ───────────────────────────────────────────────────────────────────
DATA_ROOT = Path(__file__).parent.parent / "src" / "reinvention_ai_enterprise_memory" / "data"
OUT_DIR = Path(__file__).parent / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

METHOD1_SUMMARIES_DIR = DATA_ROOT / "method_one_summaries"
ARC_COMPANIONS_DIR = DATA_ROOT / "arc" / "companions"

LITELLM_URL = os.getenv("LITELLM_PROXY_URL", "https://dev01.riai-le.accenture.com/litellm")
LITELLM_KEY = os.getenv("LITELLM_API_KEY", "")

DEFAULT_MODEL = "sonnet-4-5"

ALL_CATEGORIES = [
    "short_phrase",
    "natural_question",
    "synonym",
    "combination",
    "jargon",
    "user_intent",
    "adversarial",
]

# Default categories per corpus
METHOD1_CATEGORIES = ALL_CATEGORIES          # all 7 → ~189 queries
ARC_CATEGORIES_DEFAULT = [                   # 3 hardest → ~441 queries
    "short_phrase",
    "natural_question",
    "adversarial",
]

# ARC near-dup similarity: companions sharing ≥N offerings are genuinely similar solutions
# (offerings are highly specific, e.g. "Discover & Envision journey to digital core with SAP")
BROAD_CATEGORIES = {"short_phrase", "synonym", "user_intent"}
ARC_NEAR_DUP_MIN_OVERLAP = 2   # shared offerings (very specific signal)

# ── LLM call ─────────────────────────────────────────────────────────────────

def call_llm(prompt: str, model: str, dry_run: bool = False) -> str:
    if dry_run:
        log.info("[DRY RUN] Would call %s with prompt (len=%d)", model, len(prompt))
        return json.dumps([f"Sample {model} question?"] * 7)

    resp = requests.post(
        f"{LITELLM_URL}/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {LITELLM_KEY}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.8,
            "max_tokens": 1024,
        },
        timeout=90,
    )
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"].strip()


def parse_category_json(raw: str, categories: list[str]) -> dict[str, str]:
    """
    Expects LLM to return a JSON object keyed by category name.
    Falls back to positional extraction if plain JSON array is returned.
    """
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1:
        try:
            obj = json.loads(raw[start:end + 1])
            return {k: str(v).strip() for k, v in obj.items() if k in categories and str(v).strip()}
        except json.JSONDecodeError:
            pass
    # Fallback: try JSON array, map positionally
    start = raw.find("[")
    end = raw.rfind("]")
    if start != -1 and end != -1:
        try:
            arr = json.loads(raw[start:end + 1])
            return {categories[i]: str(q).strip() for i, q in enumerate(arr) if i < len(categories)}
        except json.JSONDecodeError:
            pass
    # Last resort: extract lines
    result = {}
    for line in raw.splitlines():
        for cat in categories:
            if cat in line.lower() and ":" in line:
                val = line.split(":", 1)[1].strip().strip('"').strip("'")
                if len(val) > 10:
                    result[cat] = val
    return result


# ── Prompts ───────────────────────────────────────────────────────────────────

METHOD1_PROMPT = """You are building a rigorous retrieval evaluation benchmark for an enterprise knowledge system.

Below is a document describing an Accenture delivery method:

---
{content}
---

Generate exactly one query per category listed below. Each query must:
- NEVER mention the method name or any proper noun from the title
- Be clearly answerable by this specific document (not a generic query)
- Reflect how real users actually search (not polished documentation language)

Categories and their styles:

short_phrase: 2-6 words, keyword-style (e.g. "cloud migration cost reduction approach")
natural_question: a full sentence question a consultant might type (e.g. "What approach should we use when migrating legacy apps to cloud?")
synonym: rephrase the core concept using alternative terminology or industry synonyms — avoid any words used in the document title
combination: a query that combines TWO distinct sub-topics or phases from the document into one search
jargon: use domain-specific technical terms, acronyms, or industry buzzwords relevant to this method
user_intent: start with "we need to", "how do we", or "our client wants to" — outcome-focused business language
adversarial: describe a symptom, pain point, or adjacent concept that INDIRECTLY points to this method — do NOT describe the method itself; make this the hardest query to match

Return ONLY a JSON object with exactly these keys: {keys}
No markdown, no explanation. Example format:
{{
  "short_phrase": "...",
  "natural_question": "...",
  "synonym": "...",
  "combination": "...",
  "jargon": "...",
  "user_intent": "...",
  "adversarial": "..."
}}
"""

ARC_PROMPT = """You are building a rigorous retrieval evaluation benchmark for an enterprise knowledge system.

Below is an Accenture solution/offering:

Name: {name}
Journey: {journey}
Industries: {industries}
Services: {services}
Offerings: {offerings}
Assets: {assets}
Summary: {summary}

Generate exactly one query per category listed below. Each query must:
- NEVER mention the solution/offering name or brand names
- Be clearly best answered by this specific solution
- Reflect natural client or consultant search behaviour

Categories:

short_phrase: 2-6 words keyword-style search (e.g. "AI-driven claims processing automation")
natural_question: full natural-language question (e.g. "How can we use AI to automate insurance claims handling?")
synonym: rephrase using alternative terms — avoid words from the solution name; use near-synonyms
combination: combines TWO distinct aspects (e.g. industry + capability, or two separate services offered)
jargon: domain-specific acronyms, technical terminology, or consulting/industry buzzwords
user_intent: "we need to…", "how do we…", or "our [role] wants to…" — business outcome framing
adversarial: describe a downstream symptom or business pain, NOT the solution — this is the hardest; make it require inference

Return ONLY a JSON object with exactly these keys: {keys}
No markdown, no explanation. Example format:
{{
  "short_phrase": "...",
  "natural_question": "...",
  "adversarial": "..."
}}
"""


# ── Near-duplicate detection for ARC ─────────────────────────────────────────

def build_arc_near_dups(files: list[Path]) -> dict[str, list[str]]:
    """
    For each companion slug, return a list of other companion slugs that are
    semantically near-duplicates (same journey + ≥N overlapping tags).
    Used to annotate broad-category queries with multiple relevant_docs.
    """
    meta: dict[str, dict] = {}
    for fp in files:
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            slug = data.get("slug", fp.stem)
            tags = set(data.get("offerings", []))  # offerings are specific, unlike broad industry/service tags
            meta[slug] = {"tags": tags}
        except Exception:
            continue

    near_dups: dict[str, list[str]] = defaultdict(list)
    slugs = list(meta.keys())
    for i, s1 in enumerate(slugs):
        for s2 in slugs[i + 1:]:
            m1, m2 = meta[s1], meta[s2]
            overlap = len(m1["tags"] & m2["tags"])
            if overlap >= ARC_NEAR_DUP_MIN_OVERLAP:
                near_dups[s1].append(s2)
                near_dups[s2].append(s1)

    total = sum(len(v) for v in near_dups.values()) // 2
    log.info("Near-dup pairs found: %d (threshold: ≥%d shared offerings)",
             total, ARC_NEAR_DUP_MIN_OVERLAP)
    return dict(near_dups)


# ── Method1 generation ───────────────────────────────────────────────────────

def generate_method1(model: str, dry_run: bool,
                     categories: list[str] = METHOD1_CATEGORIES) -> list[dict]:
    records = []
    files = sorted(METHOD1_SUMMARIES_DIR.glob("*.txt"))
    log.info("Generating method1 golden set: %d files × %d categories = ~%d queries",
             len(files), len(categories), len(files) * len(categories))

    for i, fp in enumerate(files):
        slug = fp.stem
        content = fp.read_text(encoding="utf-8")[:3500]

        prompt = METHOD1_PROMPT.format(
            content=content,
            keys=json.dumps(categories),
        )
        try:
            raw = call_llm(prompt, model, dry_run)
            cat_queries = parse_category_json(raw, categories)
            if not cat_queries:
                log.warning("  No queries parsed for %s, raw: %s", slug, raw[:120])
                continue
            for cat, query in cat_queries.items():
                qid = f"m1_{i:03d}_{cat}"
                records.append({
                    "qid": qid,
                    "query": query,
                    "relevant_docs": [slug],
                    "corpus": "method1",
                    "category": cat,
                })
            log.info("  [%d/%d] %s → %d categories: %s",
                     i + 1, len(files), slug, len(cat_queries), list(cat_queries.keys()))
        except Exception as e:
            log.error("  Failed %s: %s", slug, e)

        time.sleep(0.5)

    return records


# ── ARC generation ───────────────────────────────────────────────────────────

def generate_arc(model: str, dry_run: bool,
                 categories: list[str] = ARC_CATEGORIES_DEFAULT) -> list[dict]:
    records = []
    files = sorted(ARC_COMPANIONS_DIR.glob("*.json"))
    near_dups = build_arc_near_dups(files)

    log.info("Generating ARC golden set: %d companions × %d categories = ~%d queries",
             len(files), len(categories), len(files) * len(categories))

    for i, fp in enumerate(files):
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
        except Exception as e:
            log.warning("  Skipping %s: %s", fp.name, e)
            continue

        slug = data.get("slug", fp.stem)
        assets = [a.get("name", "") for a in data.get("assets", [])[:5]]

        # Extract a short summary from description/overview field if present
        summary = ""
        for field in ("description", "overview", "summary", "subtitle", "tagline"):
            val = data.get(field, "")
            if val and len(val) > 30:
                summary = val[:300]
                break

        prompt = ARC_PROMPT.format(
            name=data.get("name", slug),
            journey=data.get("journey_title", ""),
            industries=", ".join(data.get("industries", [])[:6]),
            services=", ".join(data.get("services", [])[:6]),
            offerings=", ".join(data.get("offerings", [])[:5]),
            assets=", ".join(assets),
            summary=summary or "(not available)",
            keys=json.dumps(categories),
        )
        try:
            raw = call_llm(prompt, model, dry_run)
            cat_queries = parse_category_json(raw, categories)
            if not cat_queries:
                log.warning("  No queries parsed for %s", slug)
                continue

            companion_near_dups = near_dups.get(slug, [])

            for cat, query in cat_queries.items():
                qid = f"arc_{i:03d}_{cat}"
                # Broad categories: include near-dup companions as also-relevant
                relevant = [slug]
                if cat in BROAD_CATEGORIES and companion_near_dups:
                    relevant = [slug] + companion_near_dups
                records.append({
                    "qid": qid,
                    "query": query,
                    "relevant_docs": relevant,
                    "corpus": "arc",
                    "category": cat,
                })
            log.info("  [%d/%d] %s → %d categories (near-dups: %d)",
                     i + 1, len(files), slug, len(cat_queries), len(companion_near_dups))
        except Exception as e:
            log.error("  Failed %s: %s", slug, e)

        time.sleep(0.5)

    return records


# ── Main ─────────────────────────────────────────────────────────────────────

def write_jsonl(records: list[dict], path: Path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    log.info("Wrote %d records to %s", len(records), path)


def main():
    parser = argparse.ArgumentParser(description="Generate rigorous golden eval datasets")
    parser.add_argument("--corpus", choices=["method1", "arc", "all"], default="all")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--out-dir", default=str(OUT_DIR))
    parser.add_argument(
        "--method1-categories", nargs="+", choices=ALL_CATEGORIES,
        default=METHOD1_CATEGORIES,
        help="Query categories to generate for method1 (default: all 7)",
    )
    parser.add_argument(
        "--arc-categories", nargs="+", choices=ALL_CATEGORIES,
        default=ARC_CATEGORIES_DEFAULT,
        help="Query categories to generate for ARC (default: short_phrase natural_question adversarial)",
    )
    args = parser.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    if not LITELLM_KEY and not args.dry_run:
        log.error("LITELLM_API_KEY not set. Use --dry-run or set the env var.")
        sys.exit(1)

    if args.corpus in ("method1", "all"):
        records = generate_method1(args.model, args.dry_run, args.method1_categories)
        write_jsonl(records, out / "golden_method1.jsonl")

    if args.corpus in ("arc", "all"):
        records = generate_arc(args.model, args.dry_run, args.arc_categories)
        write_jsonl(records, out / "golden_arc.jsonl")

    log.info("Done.")


if __name__ == "__main__":
    main()
