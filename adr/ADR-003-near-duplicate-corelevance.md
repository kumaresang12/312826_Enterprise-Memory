# ADR-003: Near-Duplicate Co-Relevance Detection for ARC Corpus

**Date**: 2026-06-04  
**Status**: Accepted

---

## Context

The ARC corpus contains 147 AI Readiness Companion (ARC) documents. Many are variants of the same offering (e.g. "SAP S/4HANA Migration — Finance" and "SAP S/4HANA Migration — HR"). When generating golden qrels, a query about the generic SAP migration offering should mark **all relevant variants** as correct answers, not just the one document it was generated from.

Failing to account for this creates false negatives: the retrieval pipeline correctly returns a semantically equivalent document, but the eval marks it as a miss because only one `relevant_doc` slug was in the qrels.

We needed a principled way to detect which documents are near-duplicates of each other so that broad queries get co-relevance annotations.

---

## Decision

Use the **`offerings` field** as the similarity signal. Two ARC companions are considered near-duplicates if they share **≥ 2 offerings** from their offerings lists, after filtering out generic industry/service tags.

### Filtered tags (too broad to be meaningful)

```
Cross Industry, Consulting, Strategy, Technology, Operations, Multi Service,
Financial Services, Healthcare, Retail, Manufacturing, Public Service,
Energy, Communications, Products
```

These appear in 100+ companions and carry no discriminative signal.

### Outcome

- 51 near-duplicate pairs found, covering 21 companions
- All 21 are SAP-variant companions sharing specific SAP-related offerings
- Only **broad query categories** get co-relevance annotations: `short_phrase`, `synonym`, `user_intent`
- Specific categories (`natural_question`, `adversarial`, `jargon`, `combination`) retain a single relevant doc — a specific question about one companion is not automatically answered by its sibling

---

## Options Considered

### 1. `journey_title` substring matching (rejected)

Initially investigated whether companions could be grouped by a shared title prefix. **All 147 companions have unique `journey_title` values.** Not usable.

### 2. Industry/service tags (rejected)

ARC companions have `industry` and `service_type` fields. Grouping by these would cluster 100+ companions together (e.g. all "Consulting" offerings). This is too broad — it would mark almost every query as relevant to dozens of documents, making eval metrics meaningless.

### 3. Embedding cosine similarity (not tried)

Would be more robust but requires generating embeddings for all companions at generation time, adding latency and complexity. The offerings-based approach is deterministic and free of model variance.

### 4. `offerings` field set intersection ≥ 2 (chosen)

Offerings are specific product/service names (e.g. "SAP S/4HANA", "SAP SuccessFactors"). Sharing ≥ 2 is strong evidence of sibling variants. Produces clean, explainable clusters.

---

## Consequences

- **Positive**: 21 golden records patched with multi-slug `relevant_docs`, preventing false negatives in eval.
- **Positive**: Co-relevance is only applied to broad query types, preserving precision for specific queries.
- **Negative**: Only catches offering-based duplicates. Style/format variants without shared offerings are missed (acceptable for current corpus size).
- **Watch out**: If new ARC companions are ingested with different structural fields, the near-dup logic in `generate_golden.py::build_arc_near_dups()` should be revisited.

---

## Threshold Rationale

| Threshold | Pairs found | Notes |
|-----------|-------------|-------|
| ≥ 1 offering shared | ~200+ | Too permissive; includes unrelated companions with one generic offering |
| **≥ 2 offerings shared** | **51 pairs / 21 docs** | Clean SAP clusters |
| ≥ 3 offerings shared | ~20 pairs | Might miss edge cases |

≥ 2 was validated by manual inspection of the resulting clusters — all were genuine variants.
