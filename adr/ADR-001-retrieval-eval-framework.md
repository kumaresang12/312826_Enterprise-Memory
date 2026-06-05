# ADR-001: Retrieval Evaluation Framework

**Date**: 2026-06-04  
**Status**: Accepted

---

## Context

We needed an offline retrieval evaluation framework to measure the quality of the Enterprise Memory retrieval pipeline. The eval needed to:

- Support multiple IR metrics (Recall, MRR, NDCG) at multiple cutoffs (k=5, k=10)
- Handle multi-document relevance judgements (qrels with multiple relevant docs per query)
- Run against a live Milvus instance, not a mock
- Be lightweight enough to iterate on quickly during development

We also needed to evaluate against the **actual production retrieval code paths** rather than reimplementing search logic, to avoid divergence between what we measure and what ships.

---

## Decision

Use **[ranx](https://github.com/AmenRa/ranx)** as the IR evaluation library, calling production retrieval code directly.

The eval (`evals/run_eval.py`) imports and calls the same `MilvusBM25SearchAdapter` classes used by the FastAPI app, rather than reimplementing search. This ensures metric parity with production behaviour.

---

## Options Considered

| Option | Pros | Cons |
|--------|------|------|
| **ranx** | Pythonic, supports Recall/MRR/NDCG/MAP, handles qrels natively, active project | Less known than BEIR/TREC tools |
| **pytrec_eval** | TREC standard, widely cited in papers | C dependency, harder to install, verbose API |
| **BEIR benchmark harness** | Pre-built datasets and standard pipelines | Heavyweight, designed for model benchmarking not retrieval pipeline eval |
| **Custom metrics in NumPy** | Full control | Reinventing the wheel; error-prone |

ranx was chosen for its clean Python API and native support for all metrics we care about without external C dependencies.

---

## Consequences

- **Positive**: Metrics are reproducible and standard; easy to add MAP, P@k etc. later.
- **Positive**: By calling production code directly, any pipeline change is automatically tested by the eval.
- **Negative**: Eval must run in an environment where `MILVUS_URL` resolves to a live Milvus instance. A separate `evals/.env.local` overrides the Docker-internal hostname (`milvus:19530`) to the host-accessible address (`localhost:19530`).
- **Watch out**: The production `hybrid_search()` applies its own weighted fusion (`0.6 dense + 0.4 BM25`) on top of a `RRFRanker()` call in the low-level pymilvus `search()`. The outer fusion is what actually determines ranking — do not confuse the two.

---

## Run Command

```bash
MILVUS_URL=http://localhost:19530 PYTHONPATH=. python evals/run_eval.py \
  --golden evals/data/golden_method1.jsonl evals/data/golden_arc.jsonl \
  --mode hybrid --top-k 10 --out evals/data/results/
```
