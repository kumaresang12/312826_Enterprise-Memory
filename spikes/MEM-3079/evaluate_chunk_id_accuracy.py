from __future__ import annotations

import argparse
import json
import os
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
from dotenv import load_dotenv

from run_spike import LiteLLMEmbedder, MilvusStore, Neo4jStore, load_json


def safe_int(value: str, default: int) -> int:
    try:
        return int(value)
    except Exception:
        return default


def _normalize_vectors(vectors: np.ndarray) -> np.ndarray:
    if vectors.size == 0:
        return vectors
    norms = np.linalg.norm(vectors, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return vectors / norms


def _top_k_indices(scores: np.ndarray, k: int) -> list[int]:
    if scores.size == 0:
        return []
    k = max(1, min(k, scores.size))
    idx = np.argpartition(-scores, k - 1)[:k]
    idx_sorted = idx[np.argsort(-scores[idx])]
    return idx_sorted.tolist()


class MilvusGraphRagRetriever:
    """Milvus Graph RAG-style retrieval over entity/relation/passage embeddings."""

    def __init__(
        self,
        embedder: LiteLLMEmbedder,
        corpus: list[dict[str, Any]],
        target_degree: int = 1,
    ) -> None:
        self.embedder = embedder
        self.corpus = corpus
        self.target_degree = max(1, target_degree)

        self.entities: list[str] = []
        self.relations: list[str] = []
        self.passages: list[str] = [item.get("text", "") for item in corpus]
        self.passage_chunk_ids: list[str] = [item.get("chunk_id", "") for item in corpus]

        self.entityid_2_relationids: dict[int, list[int]] = defaultdict(list)
        self.relationid_2_passageids: dict[int, list[int]] = defaultdict(list)

        self._build_graph()
        self._build_embeddings()
        self._build_adjacency()

    def _build_graph(self) -> None:
        for passage_id, item in enumerate(self.corpus):
            domain = item.get("domain", "document")
            journey_type = item.get("journey_type", "document_retrieval")
            intent = item.get("intent", "knowledge_lookup")
            chunk_id = item.get("chunk_id", f"chunk_{passage_id:04d}")

            triplets = [
                [domain, "has_journey", journey_type],
                [journey_type, "has_intent", intent],
                [intent, "maps_to_chunk", chunk_id],
            ]

            for triplet in triplets:
                if triplet[0] not in self.entities:
                    self.entities.append(triplet[0])
                if triplet[2] not in self.entities:
                    self.entities.append(triplet[2])

                relation = " ".join(triplet)
                if relation not in self.relations:
                    self.relations.append(relation)
                    relation_id = len(self.relations) - 1
                    self.entityid_2_relationids[self.entities.index(triplet[0])].append(relation_id)
                    self.entityid_2_relationids[self.entities.index(triplet[2])].append(relation_id)

                self.relationid_2_passageids[self.relations.index(relation)].append(passage_id)

    def _build_embeddings(self) -> None:
        entity_vectors = self.embedder.encode(self.entities) if self.entities else np.array([], dtype=np.float32)
        relation_vectors = self.embedder.encode(self.relations) if self.relations else np.array([], dtype=np.float32)
        passage_vectors = self.embedder.encode(self.passages) if self.passages else np.array([], dtype=np.float32)

        self.entity_vectors = _normalize_vectors(entity_vectors)
        self.relation_vectors = _normalize_vectors(relation_vectors)
        self.passage_vectors = _normalize_vectors(passage_vectors)

    def _build_adjacency(self) -> None:
        if not self.entities or not self.relations:
            self.entity_relation_adj = np.zeros((0, 0), dtype=np.float32)
            self.relation_adj_target_degree = np.zeros((0, 0), dtype=np.float32)
            return

        entity_relation_adj = np.zeros((len(self.entities), len(self.relations)), dtype=np.float32)
        for entity_id in range(len(self.entities)):
            relation_ids = self.entityid_2_relationids.get(entity_id, [])
            entity_relation_adj[entity_id, relation_ids] = 1.0

        relation_adj_1_degree = entity_relation_adj.T @ entity_relation_adj
        relation_adj_target_degree = relation_adj_1_degree
        for _ in range(self.target_degree - 1):
            relation_adj_target_degree = relation_adj_target_degree * relation_adj_1_degree

        self.entity_relation_adj = entity_relation_adj
        self.relation_adj_target_degree = relation_adj_target_degree

    def retrieve(self, query: dict[str, Any], top_k: int) -> list[str]:
        if not self.passages:
            return []

        query_text = query.get("user_statement", "")
        query_embedding = self.embedder.encode([query_text])[0]
        query_norm = np.linalg.norm(query_embedding)
        if query_norm == 0:
            query_norm = 1.0
        query_embedding = query_embedding / query_norm

        seed_entities = [
            query.get("domain", "document"),
            query.get("journey_type", "document_retrieval"),
            query.get("intent", "knowledge_lookup"),
        ]
        seed_entities = [str(item) for item in seed_entities if item]
        seed_embeddings = self.embedder.encode(seed_entities) if seed_entities else np.array([], dtype=np.float32)
        seed_embeddings = _normalize_vectors(seed_embeddings)

        entity_hit_ids: set[int] = set()
        if self.entity_vectors.size and seed_embeddings.size:
            for seed_vector in seed_embeddings:
                scores = self.entity_vectors @ seed_vector
                entity_hit_ids.update(_top_k_indices(scores, top_k))

        relation_hit_ids: set[int] = set()
        if self.relation_vectors.size:
            relation_scores = self.relation_vectors @ query_embedding
            relation_hit_ids.update(_top_k_indices(relation_scores, top_k))

        expanded_relation_ids: set[int] = set(relation_hit_ids)
        for relation_id in relation_hit_ids:
            if relation_id < self.relation_adj_target_degree.shape[0]:
                expanded_relation_ids.update(np.where(self.relation_adj_target_degree[relation_id] > 0)[0].tolist())

        for entity_id in entity_hit_ids:
            expanded_relation_ids.update(self.entityid_2_relationids.get(entity_id, []))

        passage_candidate_ids: set[int] = set()
        for relation_id in expanded_relation_ids:
            passage_candidate_ids.update(self.relationid_2_passageids.get(relation_id, []))

        if not passage_candidate_ids:
            passage_candidate_ids = set(range(len(self.passages)))

        candidate_ids = sorted(passage_candidate_ids)
        candidate_vectors = self.passage_vectors[candidate_ids]
        passage_scores = candidate_vectors @ query_embedding
        best_local_indices = _top_k_indices(passage_scores, top_k)
        ranked_passage_ids = [candidate_ids[i] for i in best_local_indices]

        return [self.passage_chunk_ids[idx] for idx in ranked_passage_ids if idx < len(self.passage_chunk_ids)]


def evaluate_query(
    query: dict[str, Any],
    chunk_text_by_id: dict[str, str],
    embedder: LiteLLMEmbedder,
    milvus_raw: MilvusStore,
    milvus_graph: MilvusStore,
    neo4j_store: Neo4jStore,
    milvus_graph_rag: MilvusGraphRagRetriever,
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

    milvus_graph_rag_chunk_ids = milvus_graph_rag.retrieve(query=query, top_k=top_k)
    milvus_graph_rag_top_chunk = milvus_graph_rag_chunk_ids[0] if milvus_graph_rag_chunk_ids else None
    milvus_graph_rag_accuracy = 1 if milvus_graph_rag_top_chunk == expected_chunk_id else 0
    milvus_graph_rag_hit_at_k = 1 if expected_chunk_id in milvus_graph_rag_chunk_ids else 0

    return {
        "query_id": query.get("query_id"),
        "domain": query.get("domain"),
        "user_query": user_query,
        "expected_chunk_id": expected_chunk_id,
        "expected_chunk_text_snippet": expected_chunk_text[:220],
        "raw_top_chunk_id": raw_top_chunk,
        "graph_top_chunk_id": graph_top_chunk,
        "milvus_graph_rag_top_chunk_id": milvus_graph_rag_top_chunk,
        "raw_top_text_snippet": (raw_top_text or "")[:220],
        "graph_top_text_snippet": (graph_top_text or "")[:220],
        "milvus_graph_rag_top_text_snippet": (chunk_text_by_id.get(milvus_graph_rag_top_chunk, "") or "")[:220],
        "raw_retrieved_chunk_ids": raw_retrieved_chunk_ids,
        "graph_retrieved_chunk_ids": graph_retrieved_chunk_ids,
        "milvus_graph_rag_retrieved_chunk_ids": milvus_graph_rag_chunk_ids,
        "raw_accuracy": raw_accuracy,
        "graph_accuracy": graph_accuracy,
        "milvus_graph_rag_accuracy": milvus_graph_rag_accuracy,
        "raw_hit_at_k": raw_hit_at_k,
        "graph_hit_at_k": graph_hit_at_k,
        "milvus_graph_rag_hit_at_k": milvus_graph_rag_hit_at_k,
        "graph_candidate_count": len(candidate_ids),
    }


def write_markdown_report(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)

    if not rows:
        path.write_text("# Chunk ID Accuracy Report\n\nNo rows found.\n", encoding="utf-8")
        return

    raw_accuracy = mean(row["raw_accuracy"] for row in rows)
    graph_accuracy = mean(row["graph_accuracy"] for row in rows)
    milvus_graph_rag_accuracy = mean(row["milvus_graph_rag_accuracy"] for row in rows)
    raw_hit_at_k = mean(row["raw_hit_at_k"] for row in rows)
    graph_hit_at_k = mean(row["graph_hit_at_k"] for row in rows)
    milvus_graph_rag_hit_at_k = mean(row["milvus_graph_rag_hit_at_k"] for row in rows)

    lines: list[str] = []
    lines.append("# Chunk ID Accuracy Report (Graph vs Non-Graph)")
    lines.append("")
    lines.append("## Summary")
    lines.append("")
    lines.append(f"- Non-graph top-1 accuracy: {raw_accuracy:.3f}")
    lines.append(f"- Graph top-1 accuracy: {graph_accuracy:.3f}")
    lines.append(f"- Milvus Graph RAG top-1 accuracy: {milvus_graph_rag_accuracy:.3f}")
    lines.append(f"- Non-graph hit@k: {raw_hit_at_k:.3f}")
    lines.append(f"- Graph hit@k: {graph_hit_at_k:.3f}")
    lines.append(f"- Milvus Graph RAG hit@k: {milvus_graph_rag_hit_at_k:.3f}")
    lines.append("")
    lines.append("## Per Query")
    lines.append("")
    lines.append("| query_id | domain | user_query | expected_chunk_id | expected_chunk_text | raw_top_chunk_id | raw_top_chunk_text | graph_top_chunk_id | graph_top_chunk_text | milvus_graph_rag_top_chunk_id | milvus_graph_rag_top_chunk_text | raw_retrieved_chunk_ids | graph_retrieved_chunk_ids | milvus_graph_rag_retrieved_chunk_ids | raw_accuracy | graph_accuracy | milvus_graph_rag_accuracy | raw_hit@k | graph_hit@k | milvus_graph_rag_hit@k |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---:|---:|---:|---:|---:|---:|")

    for row in rows:
        query_text = (row.get("user_query") or "").replace("|", " ").replace("\n", " ").strip()
        expected_text = (row.get("expected_chunk_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        raw_top_text = (row.get("raw_top_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        graph_top_text = (row.get("graph_top_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        milvus_graph_rag_top_text = (row.get("milvus_graph_rag_top_text_snippet") or "-").replace("|", " ").replace("\n", " ")
        raw_ids = ", ".join(row.get("raw_retrieved_chunk_ids") or []) or "-"
        graph_ids = ", ".join(row.get("graph_retrieved_chunk_ids") or []) or "-"
        milvus_graph_rag_ids = ", ".join(row.get("milvus_graph_rag_retrieved_chunk_ids") or []) or "-"
        lines.append(
            "| {query_id} | {domain} | {user_query} | {expected_chunk_id} | {expected_text} | {raw_top_chunk_id} | {raw_top_text} | {graph_top_chunk_id} | {graph_top_text} | {milvus_graph_rag_top_chunk_id} | {milvus_graph_rag_top_text} | {raw_ids} | {graph_ids} | {milvus_graph_rag_ids} | {raw_accuracy} | {graph_accuracy} | {milvus_graph_rag_accuracy} | {raw_hit_at_k} | {graph_hit_at_k} | {milvus_graph_rag_hit_at_k} |".format(
                query_id=row["query_id"],
                domain=row["domain"],
                user_query=query_text,
                expected_chunk_id=row["expected_chunk_id"],
                expected_text=expected_text,
                raw_top_chunk_id=row["raw_top_chunk_id"] or "-",
                raw_top_text=raw_top_text,
                graph_top_chunk_id=row["graph_top_chunk_id"] or "-",
                graph_top_text=graph_top_text,
                milvus_graph_rag_top_chunk_id=row.get("milvus_graph_rag_top_chunk_id") or "-",
                milvus_graph_rag_top_text=milvus_graph_rag_top_text,
                raw_ids=raw_ids,
                graph_ids=graph_ids,
                milvus_graph_rag_ids=milvus_graph_rag_ids,
                raw_accuracy=row["raw_accuracy"],
                graph_accuracy=row["graph_accuracy"],
                milvus_graph_rag_accuracy=row["milvus_graph_rag_accuracy"],
                raw_hit_at_k=row["raw_hit_at_k"],
                graph_hit_at_k=row["graph_hit_at_k"],
                milvus_graph_rag_hit_at_k=row["milvus_graph_rag_hit_at_k"],
            )
        )

    path.write_text("\n".join(lines), encoding="utf-8")


def write_metrics_readme(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Metrics README",
        "",
        "This folder contains retrieval evaluation outputs for non-graph, graph-assisted, and Milvus Graph RAG methods.",
        "",
        "## Files",
        "",
        "- `chunk_id_accuracy_metrics.json`: Raw metrics payload with summary and per-query rows for all three methods.",
        "- `chunk_id_accuracy_report.md`: Detailed per-query markdown report.",
        "- `final_retrieval_evaluation_report.md`: Executive summary report for quick review.",
        "",
        "## Metric Definitions",
        "",
        "- `raw_accuracy`: Top-1 binary accuracy for non-graph retrieval.",
        "- `graph_accuracy`: Top-1 binary accuracy for graph-assisted retrieval.",
        "- `raw_hit_at_k`: Hit@k for non-graph retrieval.",
        "- `graph_hit_at_k`: Hit@k for graph-assisted retrieval.",
        "- `milvus_graph_rag_accuracy`: Top-1 binary accuracy for Milvus Graph RAG-style retrieval.",
        "- `milvus_graph_rag_hit_at_k`: Hit@k for Milvus Graph RAG-style retrieval.",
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
    lines.append(f"- Milvus Graph RAG top-1 accuracy: {summary.get('milvus_graph_rag_top1_accuracy', 0.0):.3f}")
    lines.append(f"- Non-graph hit@k: {summary.get('raw_hit_at_k', 0.0):.3f}")
    lines.append(f"- Graph hit@k: {summary.get('graph_hit_at_k', 0.0):.3f}")
    lines.append(f"- Milvus Graph RAG hit@k: {summary.get('milvus_graph_rag_hit_at_k', 0.0):.3f}")
    lines.append("")

    lines.append("## Domain Breakdown")
    lines.append("")
    lines.append("| Domain | Query Count | Non-Graph Top-1 | Graph Top-1 | Milvus Graph RAG Top-1 | Non-Graph Hit@k | Graph Hit@k | Milvus Graph RAG Hit@k |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|---:|")

    for domain in sorted(by_domain.keys()):
        domain_rows = by_domain[domain]
        raw_acc = mean(r["raw_accuracy"] for r in domain_rows)
        graph_acc = mean(r["graph_accuracy"] for r in domain_rows)
        milvus_graph_rag_acc = mean(r["milvus_graph_rag_accuracy"] for r in domain_rows)
        raw_hit = mean(r["raw_hit_at_k"] for r in domain_rows)
        graph_hit = mean(r["graph_hit_at_k"] for r in domain_rows)
        milvus_graph_rag_hit = mean(r["milvus_graph_rag_hit_at_k"] for r in domain_rows)
        lines.append(
            f"| {domain} | {len(domain_rows)} | {raw_acc:.3f} | {graph_acc:.3f} | {milvus_graph_rag_acc:.3f} | {raw_hit:.3f} | {graph_hit:.3f} | {milvus_graph_rag_hit:.3f} |"
        )

    method_scores = {
        "non-graph": float(summary.get("raw_top1_accuracy", 0.0)),
        "graph": float(summary.get("graph_top1_accuracy", 0.0)),
        "milvus_graph_rag": float(summary.get("milvus_graph_rag_top1_accuracy", 0.0)),
    }
    winner = max(method_scores.items(), key=lambda item: item[1])[0]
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

    milvus_graph_rag = MilvusGraphRagRetriever(
        embedder=embedder,
        corpus=corpus,
        target_degree=safe_int(os.getenv("GRAPH_RAG_TARGET_DEGREE", "1"), 1),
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
                    milvus_graph_rag=milvus_graph_rag,
                    top_k=args.top_k,
                )
            )

        summary = {
            "total_queries": len(rows),
            "raw_top1_accuracy": mean(row["raw_accuracy"] for row in rows) if rows else 0.0,
            "graph_top1_accuracy": mean(row["graph_accuracy"] for row in rows) if rows else 0.0,
            "milvus_graph_rag_top1_accuracy": mean(row["milvus_graph_rag_accuracy"] for row in rows) if rows else 0.0,
            "raw_hit_at_k": mean(row["raw_hit_at_k"] for row in rows) if rows else 0.0,
            "graph_hit_at_k": mean(row["graph_hit_at_k"] for row in rows) if rows else 0.0,
            "milvus_graph_rag_hit_at_k": mean(row["milvus_graph_rag_hit_at_k"] for row in rows) if rows else 0.0,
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
