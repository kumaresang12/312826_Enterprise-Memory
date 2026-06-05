# ADR-004: Retrieval Pipeline Modes — Comparison and Baseline

**Date**: 2026-06-04  
**Status**: Accepted

---

## Context

Enterprise Memory's Milvus integration supports three retrieval modes, each with different performance characteristics:

- **Dense**: Vector similarity search using HNSW index (Cohere multilingual embeddings, 1024 dims, IP metric)
- **Sparse**: BM25 keyword search using `SPARSE_INVERTED_INDEX`
- **Hybrid**: Weighted fusion of dense + sparse scores

We needed to understand which mode performs best on our corpora and whether the hybrid weighting was justified, so we ran all three modes against the same golden dataset and compared.

---

## Decision

**Hybrid mode is the production default and the primary eval target.** Dense and sparse are evaluated as ablations, not as deployment candidates.

The hybrid weighting is: `score = 0.6 × dense_score + 0.4 × BM25_score`

---

## Pipeline Details

### Dense (`_search_hybrid_pymilvus`)
- HNSW search on `dense_vector` field
- `ef = max(64, top_k)` — this is the production value; early eval mistakenly used `ef=128`
- Over-fetches `3 × top_k`, then deduplicates by `source_id` keeping the highest-score chunk per document

### Sparse (`MilvusBM25SearchAdapter.search_bm25`)
- BM25 over `sparse_vector` field
- Returns up to `top_k` results directly

### Hybrid (`MilvusBM25SearchAdapter.hybrid_search`)
- Runs dense and sparse in parallel with `fusion_k = top_k * 3`
- Applies **min-max normalisation** to each score list independently
- Weighted fusion: `0.6 × norm_dense + 0.4 × norm_BM25`
- Deduplicates by version, truncates to `top_k`

> **Note**: The low-level `pymilvus.search()` call passes an `RRFRanker()` object, but `hybrid_search()` **ignores that ranking** and applies its own weighted fusion afterwards. The `RRFRanker` does not influence the final result.

---

## Comparison Results (Rigorous Multi-Category Golden Dataset)

Evaluated on the rigorous golden dataset: **441 ARC queries** (3 categories × 147 docs) and **189 method1 queries** (7 categories × 27 docs). All three modes run at `top_k=10`.

Result files: `evals/data/results/eval_*_20260604_21*.json`

### ARC Corpus (441 queries)

| Category | Dense MRR | Dense Rec | Dense NDCG | Sparse MRR | Sparse Rec | Sparse NDCG | **Hybrid MRR** | **Hybrid Rec** | **Hybrid NDCG** |
|---|---|---|---|---|---|---|---|---|---|
| adversarial | 0.282 | 0.510 | 0.336 | 0.115 | 0.347 | 0.169 | **0.284** | **0.531** | **0.342** |
| natural_question | 0.492 | 0.816 | 0.569 | 0.271 | 0.551 | 0.337 | **0.514** | **0.823** | **0.588** |
| short_phrase | 0.316 | 0.554 | 0.353 | 0.316 | 0.543 | 0.368 | **0.422** | **0.624** | **0.452** |
| **Overall** | 0.363 | 0.627 | 0.419 | 0.234 | 0.480 | 0.291 | **0.407** | **0.659** | **0.461** |

### Method1 Corpus (189 queries)

| Category | Dense MRR | Dense Rec | Dense NDCG | Sparse MRR | Sparse Rec | Sparse NDCG | **Hybrid MRR** | **Hybrid Rec** | **Hybrid NDCG** |
|---|---|---|---|---|---|---|---|---|---|
| adversarial | 0.515 | 0.852 | 0.594 | 0.297 | 0.741 | 0.401 | **0.519** | **0.889** | **0.605** |
| combination | **0.710** | 0.963 | **0.771** | 0.565 | 0.741 | 0.609 | 0.684 | 0.963 | 0.752 |
| jargon | 0.733 | 1.000 | 0.797 | 0.785 | 1.000 | 0.838 | **0.823** | 1.000 | **0.867** |
| natural_question | **0.857** | 1.000 | **0.893** | 0.561 | 0.852 | 0.630 | 0.758 | 1.000 | 0.818 |
| short_phrase | 0.687 | 0.963 | 0.754 | **0.721** | **1.000** | **0.789** | 0.708 | 0.963 | 0.771 |
| synonym | 0.479 | 0.889 | 0.578 | 0.386 | 0.778 | 0.477 | **0.496** | 0.852 | **0.583** |
| user_intent | **0.792** | 0.963 | **0.835** | 0.656 | 0.926 | 0.724 | 0.776 | **1.000** | 0.833 |
| **Overall** | **0.682** | 0.947 | 0.746 | 0.567 | 0.862 | 0.638 | 0.681 | **0.952** | **0.747** |

---

## Key Observations

1. **Hybrid wins cleanly on ARC** across all categories and all three metrics. BM25 adds meaningful signal on `short_phrase` (+10pp MRR vs dense). Sparse alone is the clear loser (NDCG@10=0.291 overall).

2. **Dense and Hybrid are statistically tied on method1 overall** (MRR 0.682 vs 0.681, NDCG 0.746 vs 0.747). The current 0.6/0.4 weighting neither helps nor hurts at the aggregate level.

3. **BM25 wins on `short_phrase` for method1** — sparse Recall@10=1.000 and NDCG=0.789 vs dense 0.963/0.754. Exact keyword matching dominates for 2-4 word queries on a small corpus.

4. **Dense beats hybrid on `natural_question` for method1** — MRR 0.857 vs 0.758, NDCG 0.893 vs 0.818. Adding BM25 weight actively dilutes the strong semantic signal for full-sentence questions.

5. **BM25 contributes positively on `jargon`** — hybrid NDCG 0.867 vs dense 0.797. Domain-specific terms are well-represented in both the index and the BM25 vocabulary.

6. **Adversarial is structurally hard** — even dense only reaches MRR@10=0.515 (method1) and 0.282 (ARC). This is a symptom-vs-solution gap that retrieval weighting alone can't fix.

7. **Synonym is the second-hardest for method1** (hybrid MRR@10=0.496) — Cohere multilingual embeddings don't fully bridge terminology gaps in the business document corpus.

---

## Weighting Implications

The flat 0.6/0.4 weighting is a reasonable global default but leaves performance on the table for specific query types. A query-type-aware routing or per-context weight tuning could yield:

| If query type is... | Recommended weight shift |
|---|---|
| `natural_question` | Increase dense weight (BM25 hurts) |
| `short_phrase` / `jargon` | Increase BM25 weight (BM25 adds signal) |
| `adversarial` / `synonym` | Consider re-ranking; weighting alone won't fix |

---

## Potential Next Steps

- Investigate re-ranking (cross-encoder) for adversarial queries specifically
- Tune hybrid weights per context or query type (natural_question → more dense; jargon/short_phrase → more BM25)
- Increase ARC categories to 7 (add `synonym`, `combination`, `jargon`, `user_intent`) for parity with method1
- Evaluate via the HTTP `/v1/retrieval` API endpoint for true end-to-end testing (currently bypassed)
