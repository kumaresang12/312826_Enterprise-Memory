# ADR-002: Golden Dataset Generation Strategy

**Date**: 2026-06-04  
**Status**: Accepted

---

## Context

A retrieval eval requires a **golden dataset**: a set of queries paired with known-relevant document IDs (qrels). We needed golden data for two corpora:

1. **method1** — 27 ingested documents (business/process documents)
2. **ARC** — 147 AI Readiness Companion JSONs (structured consulting offerings with title, description, offerings list)

Requirements:
- Enough query diversity to surface weaknesses, not just confirm the pipeline works
- Realistic queries that mirror actual user behaviour
- Manageable generation cost (automated, not human-labelled)

An early version used one simple natural-language query per document. This produced inflated scores (e.g. ARC Recall@10 = 0.898) that masked real weaknesses because the queries were essentially paraphrases of the document title.

---

## Decision

Use an **LLM to generate 7 structurally diverse query categories per document**, implemented in `evals/generate_golden.py`.

### Categories

| Category | Intent | Why it's hard |
|----------|--------|---------------|
| `short_phrase` | 2-4 word keyword search | Tests BM25 precision; no context |
| `natural_question` | Full natural language question | Closest to real user queries |
| `synonym` | Same concept, different vocabulary | Tests embedding generalisation |
| `combination` | Multi-facet query combining two aspects | Tests recall across compound intent |
| `jargon` | Domain/technical terminology query | Tests if the pipeline rewards domain terms |
| `user_intent` | Outcome-focused, no domain jargon | Tests semantic understanding over keywords |
| `adversarial` | Symptom/problem description, not solution | Hardest; tests if retrieval can bridge the gap |

### Coverage

- **method1**: all 7 categories × 27 docs = **189 queries**
- **ARC**: 3 categories (`short_phrase`, `natural_question`, `adversarial`) × 147 docs = **441 queries**

ARC uses fewer categories because the companion documents are shorter and more structured; generating 7 categories per companion would likely produce repetitive queries. The 3 categories cover the range from easy (natural_question) to hard (adversarial).

### LLM output format

The prompt requests a **JSON object keyed by category name** to make parsing unambiguous. A fallback parser handles cases where the LLM returns a plain array or newline-separated list.

---

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **Human annotation** | Highest quality, realistic | Expensive, slow, doesn't scale |
| **One LLM query per doc (v1)** | Fast, cheap | Inflated scores; misses query diversity |
| **BEIR-style synthetic** | Standardised | Built for model benchmarking; overkill |
| **7-category LLM (chosen)** | Catches structural weaknesses cheaply | LLM quality variance; requires parse fallback |

---

## Consequences

- **Positive**: Scores dropped significantly vs. v1 (ARC MRR@10: 0.595 → 0.407), revealing genuine weaknesses rather than confirming obvious results.
- **Positive**: Per-category breakdown in eval output (`run_eval.py`) pinpoints where the pipeline struggles.
- **Negative**: Generation requires a LiteLLM endpoint and takes ~10–15 min for 630 queries due to rate limits.
- **Watch out**: Adversarial queries for ARC scored very low (Recall@10 = 0.531). This is expected — ARC companions describe consulting offerings in marketing language, and symptom-based queries are genuinely out-of-distribution. Treat adversarial ARC scores as an aspirational target, not a baseline.

---

## Golden Data Files

| File | Corpus | Queries | Categories |
|------|--------|---------|------------|
| `evals/data/golden_method1.jsonl` | method1 | 189 | 7 |
| `evals/data/golden_arc.jsonl` | ARC | 441 | 3 |

### Record Format

```json
{
  "qid": "m1_000_short_phrase",
  "query": "enterprise data governance policy",
  "relevant_docs": ["some-doc-slug"],
  "corpus": "method1",
  "category": "short_phrase"
}
```

---

## Regenerating

```bash
PYTHONPATH=. python evals/generate_golden.py \
  --corpus all \
  --method1-categories short_phrase natural_question synonym combination jargon user_intent adversarial \
  --arc-categories short_phrase natural_question adversarial \
  --out evals/data/
```
