"""
Retrieval evaluation using ranx — measures Recall, MRR, and NDCG at @5 and @10.

Three retrieval modes mirror the EM production API:
  dense   — HNSW inner-product search, ef=max(64, top_k)  (matches _search_hybrid_pymilvus)
  sparse  — BM25 only via SPARSE_INVERTED_INDEX
  hybrid  — dense + sparse with min-max normalisation, weighted fusion 0.6/0.4 (matches hybrid_search)

Usage:
    # Run all three modes for all corpora:
    python evals/run_eval.py --golden evals/data/golden_method1.jsonl evals/data/golden_arc.jsonl --mode all

    # Run a single mode:
    python evals/run_eval.py --golden evals/data/golden_arc.jsonl --mode hybrid

    # Restrict to one corpus:
    python evals/run_eval.py --golden evals/data/golden_arc.jsonl --mode dense --corpus arc

    # Save results JSON:
    python evals/run_eval.py --golden evals/data/golden_method1.jsonl --mode all --out evals/data/results/
"""

import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).parent.parent))
load_dotenv()
load_dotenv(Path(__file__).parent / ".env.local", override=True)  # e.g. MILVUS_URL=http://localhost:19530

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

# ── Corpus config ─────────────────────────────────────────────────────────────

CORPUS_CONFIG = {
    "method1": {
        "tenant_id": "emtenant1",
        "classification_context": "method1",
        "language": "en",
        "collection": "_emtenant1_method1_en_embeddings",
    },
    "arc": {
        "tenant_id": "em_arc",
        "classification_context": "arc",
        "language": "en",
        "collection": "_em_arc_arc_en_embeddings",
    },
}

MILVUS_URL = os.getenv("MILVUS_URL", "http://localhost:19530")
MILVUS_TOKEN = os.getenv("MILVUS_TOKEN", "milvus-enterprise-memory-token-2026")
LITELLM_URL = os.getenv("LITELLM_PROXY_URL", "https://dev01.riai-le.accenture.com/litellm")
LITELLM_KEY = os.getenv("LITELLM_API_KEY", "")
EMBEDDING_MODEL = "cohere.embed-multilingual-v3"

ALL_MODES = ["dense", "sparse", "hybrid"]

# ── Embedding ─────────────────────────────────────────────────────────────────

def embed_queries(queries: list[str]) -> list[list[float]]:
    """Embed a batch of queries via LiteLLM (Cohere, max 96 per call)."""
    import requests as req
    resp = req.post(
        f"{LITELLM_URL}/v1/embeddings",
        headers={"Authorization": f"Bearer {LITELLM_KEY}", "Content-Type": "application/json"},
        json={"model": EMBEDDING_MODEL, "input": queries},
        timeout=120,
    )
    resp.raise_for_status()
    data = resp.json()["data"]
    data.sort(key=lambda x: x["index"])
    return [d["embedding"] for d in data]


def embed_all(queries: list[str]) -> list[list[float]]:
    """Embed all queries in batches of 96."""
    batch_size = 96
    all_vectors: list[list[float]] = []
    for i in range(0, len(queries), batch_size):
        batch = queries[i:i + batch_size]
        vecs = embed_queries(batch)
        all_vectors.extend(vecs)
        log.info("  Embedded %d/%d", min(i + batch_size, len(queries)), len(queries))
        time.sleep(0.3)
    return all_vectors


# ── Result extraction helpers ─────────────────────────────────────────────────

def _parse_meta(raw) -> dict:
    if isinstance(raw, str):
        try:
            return json.loads(raw)
        except Exception:
            return {}
    return raw or {}


def _slug_from_hit(hit: dict) -> str:
    meta = _parse_meta(hit.get("metadata", {}))
    return meta.get("source_id") or hit.get("source_id") or meta.get("project_id") or ""


def _dedup_by_slug(hits: list[dict]) -> list[dict]:
    """Deduplicate chunks: keep highest-score hit per source_id."""
    seen: dict[str, dict] = {}
    for h in hits:
        slug = _slug_from_hit(h)
        if slug and (slug not in seen or h.get("score", 0) > seen[slug].get("score", 0)):
            seen[slug] = h
    # Preserve score order
    return sorted(seen.values(), key=lambda x: x.get("score", 0), reverse=True)


# ── Dense retrieval (matches _search_hybrid_pymilvus) ────────────────────────

def search_dense(collection_name: str, query_vectors: list[list[float]],
                 top_k: int) -> list[list[dict]]:
    """
    HNSW dense search. ef=max(64, top_k) matches _search_hybrid_pymilvus in milvus_adapter.py.
    Returns list-of-lists of {source_id, score}.
    """
    from pymilvus import Collection, connections
    connections.connect(uri=MILVUS_URL, token=MILVUS_TOKEN)
    col = Collection(collection_name)
    col.load()

    search_ef = max(64, top_k)
    results = []
    for vec in query_vectors:
        raw_hits = col.search(
            data=[vec],
            anns_field="dense_vector",
            param={"metric_type": "IP", "params": {"ef": search_ef}},
            limit=top_k * 3,  # over-fetch to survive dedup
            output_fields=["metadata"],
        )[0]
        hits = [{"metadata": h.entity.get("metadata"), "score": float(h.score)} for h in raw_hits]
        hits = _dedup_by_slug(hits)[:top_k]
        results.append(hits)
    return results


# ── Sparse retrieval (BM25) ───────────────────────────────────────────────────

def search_sparse(collection_name: str, queries: list[str], tenant_id: str,
                  top_k: int) -> list[list[dict]]:
    """
    BM25 sparse search via MilvusBM25SearchAdapter.search_bm25().
    Returns list-of-lists of {source_id, score}.
    """
    from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_bm25_search import (
        MilvusBM25SearchAdapter,
    )
    adapter = MilvusBM25SearchAdapter()
    results = []
    for query in queries:
        raw = adapter.search_bm25(
            collection_name=collection_name,
            query=query,
            tenant_id=tenant_id,
            top_k=top_k * 3,
        )
        hits = [{"metadata": r.get("metadata", {}), "source_id": r.get("source_id", ""),
                 "score": r.get("bm25_score", r.get("score", 0.0))} for r in raw]
        hits = _dedup_by_slug(hits)[:top_k]
        results.append(hits)
    return results


# ── Hybrid retrieval (matches hybrid_search: weighted score fusion 0.6/0.4) ──

def search_hybrid(collection_name: str, queries: list[str],
                  query_vectors: list[list[float]], tenant_id: str,
                  top_k: int) -> list[list[dict]]:
    """
    Weighted score fusion: dense 0.6 + BM25 0.4 (min-max normalised),
    matching MilvusBM25SearchAdapter.hybrid_search().
    Returns list-of-lists of {source_id, score}.
    """
    from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_bm25_search import (
        MilvusBM25SearchAdapter,
    )
    adapter = MilvusBM25SearchAdapter()
    results = []
    for query, vec in zip(queries, query_vectors):
        raw = adapter.hybrid_search(
            collection_name=collection_name,
            query=query,
            query_embedding=vec,
            tenant_id=tenant_id,
            top_k=top_k * 3,
            vector_weight=0.6,
            bm25_weight=0.4,
        )
        hits = [{"metadata": r.get("metadata", {}), "source_id": r.get("source_id", ""),
                 "score": r.get("score", 0.0)} for r in raw]
        hits = _dedup_by_slug(hits)[:top_k]
        results.append(hits)
    return results


# ── Evaluation ────────────────────────────────────────────────────────────────

def evaluate_corpus(records: list[dict], corpus: str, mode: str,
                    top_k: int, out_dir: Path | None) -> dict:
    """Embed queries, run retrieval in the specified mode, evaluate with ranx."""
    try:
        from ranx import Qrels, Run, evaluate
    except ImportError:
        log.error("ranx not installed. Run: pip install ranx")
        sys.exit(1)

    cfg = CORPUS_CONFIG[corpus]
    collection = cfg["collection"]
    tenant_id = cfg["tenant_id"]
    queries = [r["query"] for r in records]
    qids = [r["qid"] for r in records]

    # Embed unless sparse-only
    all_vectors: list[list[float]] = []
    if mode in ("dense", "hybrid"):
        log.info("[%s/%s] Embedding %d queries...", corpus, mode, len(queries))
        all_vectors = embed_all(queries)

    log.info("[%s/%s] Searching %s (top_k=%d)...", corpus, mode, collection, top_k)
    if mode == "dense":
        all_hits = search_dense(collection, all_vectors, top_k)
    elif mode == "sparse":
        all_hits = search_sparse(collection, queries, tenant_id, top_k)
    else:  # hybrid
        all_hits = search_hybrid(collection, queries, all_vectors, tenant_id, top_k)

    # Build ranx structures
    qrels_dict: dict[str, dict[str, int]] = {}
    run_dict: dict[str, dict[str, float]] = {}

    for qid, record, hits in zip(qids, records, all_hits):
        qrels_dict[qid] = {doc: 1 for doc in record["relevant_docs"]}
        run_dict[qid] = {}
        for rank, hit in enumerate(hits):
            slug = _slug_from_hit(hit)
            if slug:
                score = hit.get("score", 0.0)
                run_dict[qid][slug] = score if score > 0 else float(top_k - rank)

    qrels = Qrels(qrels_dict)
    run = Run(run_dict)

    metrics_to_eval = ["recall@5", "recall@10", "mrr@5", "mrr@10", "ndcg@5", "ndcg@10"]
    log.info("[%s/%s] Evaluating with ranx...", corpus, mode)
    results = evaluate(qrels, run, metrics_to_eval, make_comparable=True)

    # Per-category breakdown (if category field present)
    categories = sorted({r.get("category", "unset") for r in records})
    by_category: dict[str, dict] = {}
    if len(categories) > 1 or categories != ["unset"]:
        for cat in categories:
            cat_records = [r for r in records if r.get("category", "unset") == cat]
            cat_qids = {r["qid"] for r in cat_records}
            cat_qrels = Qrels({qid: v for qid, v in qrels_dict.items() if qid in cat_qids})
            cat_run = Run({qid: v for qid, v in run_dict.items() if qid in cat_qids})
            by_category[cat] = evaluate(cat_qrels, cat_run, metrics_to_eval, make_comparable=True)

    # Pretty-print overall table
    print(f"\n{'=' * 56}")
    print(f"  Corpus: {corpus}  |  Mode: {mode}  |  Queries: {len(records)}  |  @K: {top_k}")
    print(f"{'=' * 56}")
    print(f"  {'Metric':<20} {'@5':>8} {'@10':>8}")
    print(f"  {'-' * 38}")
    for metric in ["recall", "mrr", "ndcg"]:
        v5 = results.get(f"{metric}@5", 0.0)
        v10 = results.get(f"{metric}@10", 0.0)
        print(f"  {metric.upper():<20} {v5:>8.4f} {v10:>8.4f}")

    # Per-category MRR@10
    if by_category:
        print(f"\n  {'Category':<26} {'MRR@10':>8} {'Recall@10':>10} {'n':>5}")
        print(f"  {'-' * 52}")
        for cat in sorted(by_category):
            cat_records_n = sum(1 for r in records if r.get("category", "unset") == cat)
            mrr = by_category[cat].get("mrr@10", 0.0)
            rec = by_category[cat].get("recall@10", 0.0)
            print(f"  {cat:<26} {mrr:>8.4f} {rec:>10.4f} {cat_records_n:>5}")
    print(f"{'=' * 56}\n")

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        out_path = out_dir / f"eval_{corpus}_{mode}_{ts}.json"
        with open(out_path, "w") as f:
            json.dump({
                "corpus": corpus, "mode": mode, "top_k": top_k,
                "n_queries": len(records), "results": results,
                "by_category": by_category,
            }, f, indent=2)
        log.info("Results saved to %s", out_path)

    return results


# ── Main ─────────────────────────────────────────────────────────────────────

def load_golden(path: Path) -> dict[str, list[dict]]:
    """Load JSONL golden file, split by corpus."""
    by_corpus: dict[str, list[dict]] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            corpus = r.get("corpus", "unknown")
            by_corpus.setdefault(corpus, []).append(r)
    return by_corpus


def main():
    parser = argparse.ArgumentParser(description="Evaluate retrieval quality with ranx")
    parser.add_argument("--golden", nargs="+", required=True,
                        help="Path(s) to golden JSONL file(s)")
    parser.add_argument("--top-k", type=int, default=10,
                        help="Results to retrieve per query (default: 10)")
    parser.add_argument("--mode", choices=ALL_MODES + ["all"], default="all",
                        help="Retrieval mode: dense | sparse | hybrid | all (default: all)")
    parser.add_argument("--corpus", choices=list(CORPUS_CONFIG),
                        help="Restrict to a single corpus")
    parser.add_argument("--out", default=None,
                        help="Directory to save result JSON files")
    args = parser.parse_args()

    if not LITELLM_KEY:
        log.error("LITELLM_API_KEY not set.")
        sys.exit(1)

    modes = ALL_MODES if args.mode == "all" else [args.mode]
    out_dir = Path(args.out) if args.out else None

    all_records: dict[str, list[dict]] = {}
    for golden_path in args.golden:
        for corpus, records in load_golden(Path(golden_path)).items():
            all_records.setdefault(corpus, []).extend(records)

    if args.corpus:
        all_records = {k: v for k, v in all_records.items() if k == args.corpus}

    if not all_records:
        log.error("No records found. Check --golden path(s).")
        sys.exit(1)

    for corpus, records in sorted(all_records.items()):
        if corpus not in CORPUS_CONFIG:
            log.warning("Unknown corpus '%s' — skipping.", corpus)
            continue
        for mode in modes:
            log.info("=== corpus=%s  mode=%s  n=%d ===", corpus, mode, len(records))
            evaluate_corpus(records, corpus, mode, args.top_k, out_dir)

    log.info("Evaluation complete.")


if __name__ == "__main__":
    main()
