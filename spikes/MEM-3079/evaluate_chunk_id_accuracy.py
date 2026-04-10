from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from dotenv import load_dotenv

from run_spike import LiteLLMEmbedder, MilvusStore, Neo4jStore, load_json


def safe_int(value: str, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


def evaluate_query(
    query: dict[str, Any],
    chunk_text_by_id: dict[str, str],
    embedder: LiteLLMEmbedder,
    milvus_raw: MilvusStore,
    milvus_graph: MilvusStore,
    neo4j_store: Neo4jStore,
    top_k: int,
) -> dict[str, Any]:
    user_query = query.get("user_statement", "")
    expected_chunk_id = query.get("expected_chunk_id")
    if not expected_chunk_id:
        relevant = query.get("relevant_chunk_ids") or []
        expected_chunk_id = relevant[0] if relevant else None

    if not expected_chunk_id:
        raise ValueError(f"query_id={query.get('query_id')} has no expected chunk id")

    expected_chunk_text = chunk_text_by_id.get(expected_chunk_id, "")

    raw_vector = embedder.encode([query["user_statement"]])[0]
    raw_hits = milvus_raw.search(vector=raw_vector, top_k=top_k, candidate_chunk_ids=None)
    raw_top_chunk = raw_hits[0].chunk_id if raw_hits else None
    raw_top_text = raw_hits[0].text if raw_hits else None
    raw_accuracy = 1 if raw_top_chunk == expected_chunk_id else 0
    raw_hit_at_k = 1 if any(hit.chunk_id == expected_chunk_id for hit in raw_hits) else 0

    structured_query = f"{query['intent']} {query['journey_type']} {query['domain']}"
    graph_vector = embedder.encode([structured_query])[0]
    candidate_ids = neo4j_store.get_candidate_chunk_ids(
        domain=query["domain"],
        journey_type=query["journey_type"],
        intent=query["intent"],
    )
    graph_hits = milvus_graph.search(
        vector=graph_vector,
        top_k=top_k,
        candidate_chunk_ids=candidate_ids,
    )
    graph_top_chunk = graph_hits[0].chunk_id if graph_hits else None
    graph_top_text = graph_hits[0].text if graph_hits else None
    graph_accuracy = 1 if graph_top_chunk == expected_chunk_id else 0
    graph_hit_at_k = 1 if any(hit.chunk_id == expected_chunk_id for hit in graph_hits) else 0

    raw_retrieved_chunk_ids = [hit.chunk_id for hit in raw_hits]
    graph_retrieved_chunk_ids = [hit.chunk_id for hit in graph_hits]

    return {
        "query_id": query.get("query_id"),
        "domain": query.get("domain"),
        "user_query": user_query,
        "expected_chunk_id": expected_chunk_id,
        "expected_chunk_text_snippet": expected_chunk_text[:220],
        "raw_top_chunk_id": raw_top_chunk,
        "graph_top_chunk_id": graph_top_chunk,
        "raw_top_text_snippet": (raw_top_text or "")[:220],
        "graph_top_text_snippet": (graph_top_text or "")[:220],
        "raw_retrieved_chunk_ids": raw_retrieved_chunk_ids,
        "graph_retrieved_chunk_ids": graph_retrieved_chunk_ids,
        "raw_accuracy": raw_accuracy,
        "graph_accuracy": graph_accuracy,
        "raw_hit_at_k": raw_hit_at_k,
        "graph_hit_at_k": graph_hit_at_k,
        "graph_candidate_count": len(candidate_ids),
    }


def write_markdown_report(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        path.write_text("# Chunk ID Accuracy Report\n\nNo rows found.\n", encoding="utf-8")
        return

    raw_accuracy = mean(row["raw_accuracy"] for row in rows)
    graph_accuracy = mean(row["graph_accuracy"] for row in rows)
    raw_hit_at_k = mean(row["raw_hit_at_k"] for row in rows)
    graph_hit_at_k = mean(row["graph_hit_at_k"] for row in rows)

    lines: list[str] = []
    lines.append("# Chunk ID Accuracy Report (Graph vs Non-Graph)")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Non-graph top-1 accuracy: {raw_accuracy:.3f}")
    lines.append(f"- Graph top-1 accuracy: {graph_accuracy:.3f}")
    lines.append(f"- Non-graph hit@k: {raw_hit_at_k:.3f}")
    lines.append(f"- Graph hit@k: {graph_hit_at_k:.3f}")
    lines.append("")
    lines.append("## Per Query")
    lines.append("")
    lines.append("| query_id | domain | user_query | expected_chunk_id | expected_chunk_text | raw_top_chunk_id | raw_top_chunk_text | graph_top_chunk_id | graph_top_chunk_text | raw_retrieved_chunk_ids | graph_retrieved_chunk_ids | raw_accuracy | graph_accuracy | raw_hit@k | graph_hit@k |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---:|---:|---:|---:|")

    for row in rows:
        query_text = (row.get("user_query") or "").replace("|", " ").replace("\n", " ").strip()
        expected_text = (row.get("expected_chunk_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        raw_top_text = (row.get("raw_top_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        graph_top_text = (row.get("graph_top_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        raw_ids = ", ".join(row.get("raw_retrieved_chunk_ids") or []) or "-"
        graph_ids = ", ".join(row.get("graph_retrieved_chunk_ids") or []) or "-"
        lines.append(
            "| {query_id} | {domain} | {user_query} | {expected_chunk_id} | {expected_text} | {raw_top_chunk_id} | {raw_top_text} | {graph_top_chunk_id} | {graph_top_text} | {raw_ids} | {graph_ids} | {raw_accuracy} | {graph_accuracy} | {raw_hit_at_k} | {graph_hit_at_k} |".format(
                query_id=row["query_id"],
                domain=row["domain"],
                user_query=query_text,
                expected_chunk_id=row["expected_chunk_id"],
                expected_text=expected_text,
                raw_top_chunk_id=row["raw_top_chunk_id"] or "-",
                raw_top_text=raw_top_text,
                graph_top_chunk_id=row["graph_top_chunk_id"] or "-",
                graph_top_text=graph_top_text,
                raw_ids=raw_ids,
                graph_ids=graph_ids,
                raw_accuracy=row["raw_accuracy"],
                graph_accuracy=row["graph_accuracy"],
                raw_hit_at_k=row["raw_hit_at_k"],
                graph_hit_at_k=row["graph_hit_at_k"],
            )
        )

    path.write_text("\n".join(lines), encoding="utf-8")


def write_metrics_readme(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Metrics README",
        "",
        "This folder contains retrieval evaluation outputs for graph vs non-graph methods.",
        "",
        "## Files",
        "",
        "- `chunk_id_accuracy_metrics.json`: Raw metrics payload with summary and per-query rows.",
        "- `chunk_id_accuracy_report.md`: Detailed per-query markdown report.",
        "- `final_retrieval_evaluation_report.md`: Executive summary report for quick review.",
        "",
        "## Metric Definitions",
        "",
        "- `raw_accuracy`: Top-1 binary accuracy for non-graph retrieval.",
        "- `graph_accuracy`: Top-1 binary accuracy for graph-assisted retrieval.",
        "- `raw_hit_at_k`: Hit@k for non-graph retrieval.",
        "- `graph_hit_at_k`: Hit@k for graph-assisted retrieval.",
        "",
        "### Binary Rule",
        "",
        "Per query scoring uses expected chunk ID:",
        "- `1` if predicted top chunk ID equals `expected_chunk_id`",
        "- `0` otherwise",
        "",
        "## Notes",
        "",
        "- Graph retrieval uses Neo4j candidate filtering before Milvus ranking.",
        "- Non-graph retrieval searches directly in Milvus without graph filtering.",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def write_final_report(path: Path, summary: dict[str, Any], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_domain[row.get("domain") or "unknown"].append(row)

    lines: list[str] = []
    lines.append("# Final Retrieval Evaluation Report")
    lines.append("")
    lines.append("## Overall")
    lines.append("")
    lines.append(f"- Total queries: {summary.get('total_queries', 0)}")
    lines.append(f"- Non-graph top-1 accuracy: {summary.get('raw_top1_accuracy', 0.0):.3f}")
    lines.append(f"- Graph top-1 accuracy: {summary.get('graph_top1_accuracy', 0.0):.3f}")
    lines.append(f"- Non-graph hit@k: {summary.get('raw_hit_at_k', 0.0):.3f}")
    lines.append(f"- Graph hit@k: {summary.get('graph_hit_at_k', 0.0):.3f}")
    lines.append("")

    lines.append("## Domain Breakdown")
    lines.append("")
    lines.append("| Domain | Query Count | Non-Graph Top-1 | Graph Top-1 | Non-Graph Hit@k | Graph Hit@k |")
    lines.append("|---|---:|---:|---:|---:|---:|")

    for domain in sorted(by_domain.keys()):
        domain_rows = by_domain[domain]
        raw_acc = mean(r["raw_accuracy"] for r in domain_rows)
        graph_acc = mean(r["graph_accuracy"] for r in domain_rows)
        raw_hit = mean(r["raw_hit_at_k"] for r in domain_rows)
        graph_hit = mean(r["graph_hit_at_k"] for r in domain_rows)
        lines.append(
            f"| {domain} | {len(domain_rows)} | {raw_acc:.3f} | {graph_acc:.3f} | {raw_hit:.3f} | {graph_hit:.3f} |"
        )

    winner = "graph" if summary.get("graph_top1_accuracy", 0) >= summary.get("raw_top1_accuracy", 0) else "non-graph"
    lines.append("")
    lines.append("## Conclusion")
    lines.append("")
    lines.append(f"- Better top-1 strategy (overall): **{winner}**")

    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(
        description=(
            "Evaluate retrieval as binary chunk match accuracy (1 if predicted top chunk_id matches expected_chunk_id, else 0)."
        )
    )
    parser.add_argument("--corpus", default="data/corpus_healthcare_finance.json")
    parser.add_argument("--queries", default="data/evaluation_queries_healthcare_finance.json")
    parser.add_argument("--top-k", type=int, default=safe_int(os.getenv("TOP_K", "5"), 5))
    parser.add_argument("--output-json", default="output/chunk_id_accuracy_metrics.json")
    parser.add_argument("--output-report", default="output/chunk_id_accuracy_report.md")
    parser.add_argument("--output-final-report", default="output/final_retrieval_evaluation_report.md")
    parser.add_argument("--output-metrics-readme", default="output/METRICS_README.md")
    parser.add_argument("--recreate-index", action="store_true")
    args = parser.parse_args()

    milvus_host = os.getenv("MILVUS_HOST", "localhost")
    milvus_port = os.getenv("MILVUS_PORT", "19530")

    raw_collection = os.getenv("MILVUS_RAW_COLLECTION", "mem_query_strategy_eval_raw")
    graph_collection = os.getenv("MILVUS_GRAPH_COLLECTION", "mem_query_strategy_eval_graph")

    neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password = os.getenv("NEO4J_PASSWORD", "password")

    litellm_proxy_url = os.getenv("LITELLM_PROXY_URL", "http://localhost:4000")
    litellm_api_key = os.getenv("LITELLM_API_KEY")
    litellm_embedding_model = os.getenv("LITELLM_EMBEDDING_MODEL", "cohere.embed-multilingual-v3")

    base_path = Path(__file__).resolve().parent
    corpus = load_json(base_path / args.corpus)
    queries = load_json(base_path / args.queries)
    chunk_text_by_id = {
        item.get("chunk_id"): item.get("text", "")
        for item in corpus
        if item.get("chunk_id")
    }

    if not corpus:
        raise RuntimeError("Corpus is empty")
    if not queries:
        raise RuntimeError("Query set is empty")

    embedder = LiteLLMEmbedder(
        proxy_url=litellm_proxy_url,
        model=litellm_embedding_model,
        api_key=litellm_api_key,
    )

    embedding_dim = int(embedder.encode(["ping"]).shape[1])

    milvus_raw = MilvusStore(
        host=milvus_host,
        port=milvus_port,
        collection_name=raw_collection,
        dim=embedding_dim,
        schema_type="raw",
    )
    milvus_graph = MilvusStore(
        host=milvus_host,
        port=milvus_port,
        collection_name=graph_collection,
        dim=embedding_dim,
        schema_type="graph",
    )
    neo4j_store = Neo4jStore(uri=neo4j_uri, user=neo4j_user, password=neo4j_password)

    try:
        milvus_raw.connect()
        milvus_graph.connect()

        if args.recreate_index:
            raw_embeddings = embedder.encode([item["text"] for item in corpus])
            graph_embeddings = raw_embeddings

            milvus_raw.recreate_collection()
            milvus_graph.recreate_collection()
            milvus_raw.insert_chunks(corpus, raw_embeddings)
            milvus_graph.insert_chunks(corpus, graph_embeddings)
            neo4j_store.recreate_graph(corpus)
        else:
            milvus_raw.ensure_collection()
            milvus_graph.ensure_collection()

        rows = []
        for query in queries:
            rows.append(
                evaluate_query(
                    query=query,
                    chunk_text_by_id=chunk_text_by_id,
                    embedder=embedder,
                    milvus_raw=milvus_raw,
                    milvus_graph=milvus_graph,
                    neo4j_store=neo4j_store,
                    top_k=args.top_k,
                )
            )

        summary = {
            "total_queries": len(rows),
            "raw_top1_accuracy": mean(row["raw_accuracy"] for row in rows) if rows else 0.0,
            "graph_top1_accuracy": mean(row["graph_accuracy"] for row in rows) if rows else 0.0,
            "raw_hit_at_k": mean(row["raw_hit_at_k"] for row in rows) if rows else 0.0,
            "graph_hit_at_k": mean(row["graph_hit_at_k"] for row in rows) if rows else 0.0,
        }

        output_json_path = (base_path / args.output_json).resolve()
        output_json_path.parent.mkdir(parents=True, exist_ok=True)
        output_json_path.write_text(
            json.dumps({"summary": summary, "rows": rows}, indent=2),
            encoding="utf-8",
        )

        output_report_path = (base_path / args.output_report).resolve()
        write_markdown_report(output_report_path, rows)

        output_final_report_path = (base_path / args.output_final_report).resolve()
        write_final_report(output_final_report_path, summary, rows)

        output_metrics_readme_path = (base_path / args.output_metrics_readme).resolve()
        write_metrics_readme(output_metrics_readme_path)

        print("[done] Chunk ID accuracy evaluation completed")
        print(f"- JSON: {output_json_path}")
        print(f"- Report: {output_report_path}")
        print(f"- Final Report: {output_final_report_path}")
        print(f"- Metrics README: {output_metrics_readme_path}")

    finally:
        neo4j_store.close()


if __name__ == "__main__":
    main()
