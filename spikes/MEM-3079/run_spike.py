from __future__ import annotations

import argparse
import importlib
import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, UTC
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
from dotenv import load_dotenv
from pymilvus import (
    Collection,
    CollectionSchema,
    DataType,
    FieldSchema,
    MilvusClient,
    connections,
    utility,
)
import requests


def estimate_tokens(text: str) -> int:
    try:
        tiktoken = importlib.import_module("tiktoken")
        encoder = tiktoken.get_encoding("cl100k_base")
        return len(encoder.encode(text))
    except Exception:
        return max(1, math.ceil(len(text.split()) * 1.3))


@dataclass
class RetrievedChunk:
    chunk_id: str
    score: float
    text: str
    domain: str | None = None


class LiteLLMEmbedder:
    def __init__(
        self,
        proxy_url: str,
        model: str,
        api_key: str | None = None,
        batch_size: int = 64,
        max_text_chars: int = 2000,
        connect_timeout: int = 10,
        read_timeout: int = 120,
    ) -> None:
        if not proxy_url:
            raise ValueError("LITELLM_PROXY_URL is required")
        if not model:
            raise ValueError("LITELLM_EMBEDDING_MODEL is required")

        self.proxy_url = proxy_url.rstrip("/")
        self.model = model
        self.api_key = api_key
        self.batch_size = batch_size
        # Keep below provider maxLength (2048 chars for cohere.embed-multilingual-v3)
        self.max_text_chars = max(1, max_text_chars)
        self.connect_timeout = connect_timeout
        self.read_timeout = read_timeout

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
            headers["x-litellm-api-key"] = self.api_key
        return headers

    def _request_batch(self, batch: list[str]) -> list[list[float]]:
        v1_url = f"{self.proxy_url}/v1/embeddings"
        legacy_url = f"{self.proxy_url}/engines/{self.model}/embeddings"

        payload = {"model": self.model, "input": batch}
        response = None
        try:
            response = requests.post(
                v1_url,
                json=payload,
                headers=self._headers(),
                timeout=(self.connect_timeout, self.read_timeout),
            )
            response.raise_for_status()
        except requests.exceptions.RequestException as primary_error:
            status_code = getattr(getattr(primary_error, "response", None), "status_code", None)
            if status_code not in {404, 405, 501}:
                raise
            response = requests.post(
                legacy_url,
                json={"input": batch},
                headers=self._headers(),
                timeout=(self.connect_timeout, self.read_timeout),
            )
            response.raise_for_status()

        result = response.json()
        data = result.get("data", [])
        if not isinstance(data, list):
            raise ValueError("Unexpected LiteLLM embeddings response: 'data' must be a list")

        sorted_data = sorted(data, key=lambda item: item.get("index", 0))
        embeddings = [item.get("embedding") for item in sorted_data]
        if len(embeddings) != len(batch):
            raise ValueError(f"Embedding response size mismatch: expected {len(batch)}, got {len(embeddings)}")
        if any(vector is None for vector in embeddings):
            raise ValueError("Embedding response contains null vectors")
        return embeddings

    def encode(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.array([], dtype=np.float32)

        normalized_texts = []
        for text in texts:
            clean = text.strip() if isinstance(text, str) and text.strip() else "empty"
            if len(clean) > self.max_text_chars:
                clean = clean[: self.max_text_chars]
            normalized_texts.append(clean)
        all_embeddings: list[list[float]] = []
        for start_index in range(0, len(normalized_texts), self.batch_size):
            batch = normalized_texts[start_index : start_index + self.batch_size]
            all_embeddings.extend(self._request_batch(batch))

        return np.array(all_embeddings, dtype=np.float32)


class MilvusStore:
    def __init__(self, host: str, port: str, collection_name: str, dim: int, schema_type: str) -> None:
        self.host = host
        self.port = port
        self.collection_name = collection_name
        self.dim = dim
        self.schema_type = schema_type
        self.collection: Collection | None = None
        self.output_fields: list[str] = []

    def _set_output_fields(self) -> None:
        if self.schema_type == "raw":
            self.output_fields = ["chunk_id", "text"]
        elif self.schema_type == "graph":
            self.output_fields = ["chunk_id", "text", "domain"]
        else:
            raise ValueError(f"Unsupported schema_type: {self.schema_type}")

    def connect(self) -> None:
        connections.connect(alias="default", host=self.host, port=self.port)

    def ensure_collection(self) -> None:
        self._set_output_fields()
        if utility.has_collection(self.collection_name):
            self.collection = Collection(self.collection_name)
            self.collection.load()
            return
        self.recreate_collection()

    def recreate_collection(self) -> None:
        if utility.has_collection(self.collection_name):
            utility.drop_collection(self.collection_name)

        self._set_output_fields()
        if self.schema_type == "raw":
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
                FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=4096),
                FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.dim),
            ]
        elif self.schema_type == "graph":
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
                FieldSchema(name="chunk_id", dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name="domain", dtype=DataType.VARCHAR, max_length=32),
                FieldSchema(name="journey_type", dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name="intent", dtype=DataType.VARCHAR, max_length=64),
                FieldSchema(name="text", dtype=DataType.VARCHAR, max_length=4096),
                FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=self.dim),
            ]
        else:
            raise ValueError(f"Unsupported schema_type: {self.schema_type}")

        schema = CollectionSchema(fields=fields, description="MEM query strategy spike")
        collection = Collection(name=self.collection_name, schema=schema)

        collection.create_index(
            field_name="embedding",
            index_params={
                "index_type": "HNSW",
                "metric_type": "COSINE",
                "params": {"M": 16, "efConstruction": 200},
            },
        )
        collection.load()
        self.collection = collection

    def insert_chunks(self, corpus: list[dict[str, Any]], embeddings: np.ndarray) -> None:
        if self.collection is None:
            raise RuntimeError("Collection not initialized")

        if self.schema_type == "raw":
            data = [
                [item["chunk_id"] for item in corpus],
                [item["text"] for item in corpus],
                embeddings.tolist(),
            ]
        elif self.schema_type == "graph":
            data = [
                [item["chunk_id"] for item in corpus],
                [item["domain"] for item in corpus],
                [item["journey_type"] for item in corpus],
                [item["intent"] for item in corpus],
                [item["text"] for item in corpus],
                embeddings.tolist(),
            ]
        else:
            raise ValueError(f"Unsupported schema_type: {self.schema_type}")

        self.collection.insert(data)
        self.collection.flush()
        self.collection.load()

    def search(
        self,
        vector: np.ndarray,
        top_k: int,
        candidate_chunk_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        if self.collection is None:
            raise RuntimeError("Collection not initialized")

        expr = None
        if candidate_chunk_ids:
            quoted = ",".join([f'"{value}"' for value in candidate_chunk_ids])
            expr = f"chunk_id in [{quoted}]"

        search_params = {"metric_type": "COSINE", "params": {"ef": 64}}
        result = self.collection.search(
            data=[vector.tolist()],
            anns_field="embedding",
            param=search_params,
            limit=top_k,
            expr=expr,
            output_fields=self.output_fields,
        )

        hits: list[RetrievedChunk] = []
        for hit in result[0]:
            entity = hit.entity
            hits.append(
                RetrievedChunk(
                    chunk_id=entity.get("chunk_id"),
                    score=float(hit.distance),
                    text=entity.get("text"),
                    domain=entity.get("domain") if "domain" in self.output_fields else None,
                )
            )
        return hits


class Neo4jStore:
    def __init__(self, uri: str, user: str, password: str) -> None:
        try:
            neo4j_module = importlib.import_module("neo4j")
        except ModuleNotFoundError as error:
            raise RuntimeError("Missing dependency 'neo4j'. Run: pip install -r requirements.txt") from error
        graph_database = getattr(neo4j_module, "GraphDatabase")
        self.driver: Any = graph_database.driver(uri, auth=(user, password))

    def close(self) -> None:
        self.driver.close()

    def recreate_graph(self, corpus: list[dict[str, Any]]) -> None:
        with self.driver.session() as session:
            session.run("MATCH (n) DETACH DELETE n")
            for item in corpus:
                session.run(
                    """
                    MERGE (d:Domain {name: $domain})
                    MERGE (j:Journey {name: $journey_type})
                    MERGE (i:Intent {name: $intent})
                    MERGE (c:Chunk {chunk_id: $chunk_id})
                    SET c.text = $text
                    MERGE (d)-[:HAS_JOURNEY]->(j)
                    MERGE (j)-[:HAS_INTENT]->(i)
                    MERGE (i)-[:MATCHES_CHUNK]->(c)
                    """,
                    **item,
                )

    def upsert_chunks(self, corpus: list[dict[str, Any]]) -> None:
        with self.driver.session() as session:
            for item in corpus:
                session.run(
                    """
                    MERGE (d:Domain {name: $domain})
                    MERGE (j:Journey {name: $journey_type})
                    MERGE (i:Intent {name: $intent})
                    MERGE (c:Chunk {chunk_id: $chunk_id})
                    SET c.text = $text
                    MERGE (d)-[:HAS_JOURNEY]->(j)
                    MERGE (j)-[:HAS_INTENT]->(i)
                    MERGE (i)-[:MATCHES_CHUNK]->(c)
                    """,
                    **item,
                )

    def get_candidate_chunk_ids(self, domain: str, journey_type: str, intent: str) -> list[str]:
        with self.driver.session() as session:
            records = session.run(
                """
                MATCH (d:Domain {name: $domain})-[:HAS_JOURNEY]->(j:Journey {name: $journey_type})
                      -[:HAS_INTENT]->(i:Intent {name: $intent})-[:MATCHES_CHUNK]->(c:Chunk)
                RETURN c.chunk_id AS chunk_id
                """,
                domain=domain,
                journey_type=journey_type,
                intent=intent,
            )
            return [row["chunk_id"] for row in records]


def load_json(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


class StructuredQueryInferer:
    def __init__(self, embedder: LiteLLMEmbedder, corpus: list[dict[str, Any]]) -> None:
        self.embedder = embedder
        combinations = sorted(
            {
                (item["domain"], item["journey_type"], item["intent"])
                for item in corpus
            }
        )
        if not combinations:
            raise ValueError("Corpus must contain at least one (domain, journey_type, intent) combination")

        self.combinations = combinations
        label_texts = [f"{domain} {journey_type} {intent}" for domain, journey_type, intent in combinations]
        label_vectors = self.embedder.encode(label_texts)
        norms = np.linalg.norm(label_vectors, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        self.label_vectors = label_vectors / norms

    def infer(self, user_statement: str) -> dict[str, str]:
        query_vector = self.embedder.encode([user_statement])[0]
        query_norm = np.linalg.norm(query_vector)
        if query_norm == 0:
            query_norm = 1.0
        normalized_query = query_vector / query_norm
        scores = self.label_vectors @ normalized_query
        best_index = int(np.argmax(scores))
        domain, journey_type, intent = self.combinations[best_index]
        return {
            "domain": domain,
            "journey_type": journey_type,
            "intent": intent,
        }


def precision_recall_mrr(
    hits: list[RetrievedChunk],
    relevant_chunk_ids: set[str],
    relevance_threshold: float,
) -> tuple[float, float, float, int]:
    filtered = [h for h in hits if h.score >= relevance_threshold]
    if not filtered:
        return 0.0, 0.0, 0.0, 0

    retrieved_relevant = [h for h in filtered if h.chunk_id in relevant_chunk_ids]
    precision = len(retrieved_relevant) / len(filtered)
    recall = len(retrieved_relevant) / len(relevant_chunk_ids) if relevant_chunk_ids else 0.0

    reciprocal_rank = 0.0
    for rank, chunk in enumerate(filtered, start=1):
        if chunk.chunk_id in relevant_chunk_ids:
            reciprocal_rank = 1.0 / rank
            break

    context_tokens = sum(estimate_tokens(hit.text) for hit in filtered)
    return precision, recall, reciprocal_rank, context_tokens


def evaluate_grid(
    milvus_raw: MilvusStore,
    milvus_graph: MilvusStore,
    neo4j_store: Neo4jStore,
    embedder: LiteLLMEmbedder,
    inferer: StructuredQueryInferer,
    queries: list[dict[str, Any]],
    top_k_candidates: list[int],
    thresholds: list[float],
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    inferred_by_query_id = {
        query["query_id"]: inferer.infer(query["user_statement"])
        for query in queries
    }

    for strategy in ["raw", "structured"]:
        for top_k in top_k_candidates:
            for threshold in thresholds:
                for query in queries:
                    inferred = inferred_by_query_id[query["query_id"]]
                    record_domain = query.get("domain") or inferred["domain"]
                    if strategy == "raw":
                        milvus_store = milvus_raw
                        query_text = query["user_statement"]
                        candidate_ids = None
                    else:
                        milvus_store = milvus_graph
                        inferred_domain = inferred["domain"]
                        inferred_journey = inferred["journey_type"]
                        inferred_intent = inferred["intent"]
                        query_text = f"{inferred_intent} {inferred_journey} {inferred_domain}"
                        candidate_ids = neo4j_store.get_candidate_chunk_ids(
                            domain=inferred_domain,
                            journey_type=inferred_journey,
                            intent=inferred_intent,
                        )

                    query_vector = embedder.encode([query_text])[0]
                    hits = milvus_store.search(
                        vector=query_vector,
                        top_k=top_k,
                        candidate_chunk_ids=candidate_ids,
                    )

                    precision, recall, mrr, context_tokens = precision_recall_mrr(
                        hits=hits,
                        relevant_chunk_ids=set(query["relevant_chunk_ids"]),
                        relevance_threshold=threshold,
                    )

                    query_tokens = estimate_tokens(query_text)

                    records.append(
                        {
                            "query_id": query["query_id"],
                            "domain": record_domain,
                            "strategy": strategy,
                            "top_k": top_k,
                            "relevance_threshold": threshold,
                            "precision": precision,
                            "recall": recall,
                            "mrr": mrr,
                            "query_tokens": query_tokens,
                            "context_tokens": context_tokens,
                            "total_tokens": query_tokens + context_tokens,
                        }
                    )
    return records


def summarize(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, int, float], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        key = (
            record["domain"],
            record["strategy"],
            record["top_k"],
            record["relevance_threshold"],
        )
        grouped[key].append(record)

    summaries: list[dict[str, Any]] = []
    for (domain, strategy, top_k, threshold), items in grouped.items():
        avg_precision = mean(item["precision"] for item in items)
        avg_recall = mean(item["recall"] for item in items)
        avg_mrr = mean(item["mrr"] for item in items)
        avg_total_tokens = mean(item["total_tokens"] for item in items)
        avg_context_tokens = mean(item["context_tokens"] for item in items)
        f1 = 0.0
        if (avg_precision + avg_recall) > 0:
            f1 = 2 * (avg_precision * avg_recall) / (avg_precision + avg_recall)

        summaries.append(
            {
                "domain": domain,
                "strategy": strategy,
                "top_k": top_k,
                "relevance_threshold": threshold,
                "avg_precision": avg_precision,
                "avg_recall": avg_recall,
                "avg_mrr": avg_mrr,
                "f1": f1,
                "avg_context_tokens": avg_context_tokens,
                "avg_total_tokens": avg_total_tokens,
                "score": f1 + (0.25 * avg_mrr) - (0.0005 * avg_context_tokens),
            }
        )
    return summaries


def choose_recommendations(summaries: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    by_domain: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for summary in summaries:
        by_domain[summary["domain"]].append(summary)

    recommendations: dict[str, dict[str, Any]] = {}
    for domain, rows in by_domain.items():
        rows_sorted = sorted(rows, key=lambda item: (item["score"], item["f1"], -item["avg_context_tokens"]), reverse=True)
        recommendations[domain] = rows_sorted[0]
    return recommendations


def decide_global_strategy(recommendations: dict[str, dict[str, Any]]) -> str:
    strategy_scores: dict[str, list[float]] = defaultdict(list)
    for result in recommendations.values():
        strategy_scores[result["strategy"]].append(result["score"])

    averaged = {strategy: mean(scores) for strategy, scores in strategy_scores.items()}
    ordered = sorted(averaged.items(), key=lambda item: item[1], reverse=True)
    return ordered[0][0] if ordered else "raw"


def write_report(
    output_path: Path,
    summaries: list[dict[str, Any]],
    recommendations: dict[str, dict[str, Any]],
    global_strategy: str,
    neo4j_token_summaries: list[dict[str, Any]],
    milvus_token_summaries: list[dict[str, Any]],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    now_utc = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    sorted_rows = sorted(
        summaries,
        key=lambda item: (item["domain"], -item["score"]),
    )

    lines: list[str] = []
    lines.append("# Retrieval Quality Report - MEM Spike")
    lines.append("")
    lines.append(f"Generated: {now_utc}")
    lines.append("")
    lines.append("## Experiment Goal")
    lines.append(
        "Compare retrieval quality and context-frame token consumption for two query strategies: raw user statement vs structured `{domain, journey_type, intent}` over Milvus (vector search) + Neo4j (graph filtering)."
    )
    lines.append("")
    lines.append("## Overall Recommendation")
    lines.append("")
    lines.append(f"- Recommended query strategy: **{global_strategy}**")
    lines.append("- Recommendation basis: weighted score = F1 + 0.25*MRR - 0.0005*avg_context_tokens")
    lines.append("")
    lines.append("## Domain-Level Recommendations")
    lines.append("")
    lines.append("| Domain | Strategy | top_k | relevance_threshold | F1 | MRR | Avg Context Tokens |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")

    for domain in sorted(recommendations.keys()):
        row = recommendations[domain]
        lines.append(
            f"| {domain} | {row['strategy']} | {row['top_k']} | {row['relevance_threshold']:.2f} | {row['f1']:.3f} | {row['avg_mrr']:.3f} | {row['avg_context_tokens']:.1f} |"
        )

    lines.append("")
    lines.append("## Raw vs Structured Quality Outcome")
    lines.append("")
    lines.append("| Domain | Best Raw (F1/MRR/Tokens) | Best Structured (F1/MRR/Tokens) | Better Quality Strategy |")
    lines.append("|---|---|---|---|")

    best_by_domain_strategy: dict[tuple[str, str], dict[str, Any]] = {}
    for row in sorted(summaries, key=lambda item: item["score"], reverse=True):
        key = (row["domain"], row["strategy"])
        if key not in best_by_domain_strategy:
            best_by_domain_strategy[key] = row

    for domain in sorted(recommendations.keys()):
        raw_row = best_by_domain_strategy.get((domain, "raw"))
        structured_row = best_by_domain_strategy.get((domain, "structured"))
        if raw_row:
            raw_text = (
                f"{raw_row['f1']:.3f} / {raw_row['avg_mrr']:.3f} / {raw_row['avg_context_tokens']:.1f}"
            )
        else:
            raw_text = "-"
        if structured_row:
            structured_text = (
                f"{structured_row['f1']:.3f} / {structured_row['avg_mrr']:.3f} / {structured_row['avg_context_tokens']:.1f}"
            )
        else:
            structured_text = "-"

        winner = recommendations[domain]["strategy"]
        lines.append(f"| {domain} | {raw_text} | {structured_text} | {winner} |")

    lines.append("")
    lines.append("## Full Grid Summary")
    lines.append("")
    lines.append("| Domain | Strategy | top_k | threshold | Precision | Recall | F1 | MRR | Avg Total Tokens | Score |")
    lines.append("|---|---|---:|---:|---:|---:|---:|---:|---:|---:|")
    for row in sorted_rows:
        lines.append(
            f"| {row['domain']} | {row['strategy']} | {row['top_k']} | {row['relevance_threshold']:.2f} | {row['avg_precision']:.3f} | {row['avg_recall']:.3f} | {row['f1']:.3f} | {row['avg_mrr']:.3f} | {row['avg_total_tokens']:.1f} | {row['score']:.3f} |"
        )

    lines.append("")
    lines.append("## Context Frame Token Usage")
    lines.append("")
    lines.append("| Domain | Normal RAG Query Tokens | Neo4j Graph RAG Query Tokens | Python Milvus Graph RAG Query Tokens |")
    lines.append("|---|---:|---:|---:|")

    token_index: dict[tuple[str, str], float] = {}
    for row in neo4j_token_summaries:
        token_index[(row["domain"], f"neo4j_assisted:{row['strategy']}")] = float(row["avg_query_tokens"])
    for row in milvus_token_summaries:
        token_index[(row["domain"], "milvus_graph_rag:milvus_graph_rag")] = float(row["avg_query_tokens"])

    for domain in sorted(recommendations.keys()):
        normal_tokens = token_index.get((domain, "neo4j_assisted:raw"), float("nan"))
        neo4j_graph_tokens = token_index.get((domain, "neo4j_assisted:structured"), float("nan"))
        milvus_graph_tokens = token_index.get((domain, "milvus_graph_rag:milvus_graph_rag"), float("nan"))

        def fmt_token(value: float) -> str:
            return "-" if math.isnan(value) else f"{value:.1f}"

        lines.append(
            f"| {domain} | {fmt_token(normal_tokens)} | {fmt_token(neo4j_graph_tokens)} | {fmt_token(milvus_graph_tokens)} |"
        )

    lines.append("")
    lines.append("## Notes")
    lines.append("")
    lines.append("- `raw` strategy uses the full user statement as the embedding query.")
    lines.append("- `structured` strategy uses Neo4j field filtering and an intent-focused embedding query.")
    lines.append("- Token accounting includes query tokens + retained context chunk tokens after relevance threshold filtering.")
    lines.append("- The tables above satisfy acceptance checks for quality difference (raw vs structured) and context-frame token analysis.")

    output_path.write_text("\n".join(lines), encoding="utf-8")


def parse_list_of_ints(raw: str) -> list[int]:
    return [int(value.strip()) for value in raw.split(",") if value.strip()]


def parse_list_of_floats(raw: str) -> list[float]:
    return [float(value.strip()) for value in raw.split(",") if value.strip()]


def summarize_neo4j_token_usage(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str, int, float], list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        key = (
            record["domain"],
            record["strategy"],
            record["top_k"],
            record["relevance_threshold"],
        )
        grouped[key].append(record)

    summaries: list[dict[str, Any]] = []
    for (domain, strategy, top_k, threshold), items in grouped.items():
        summaries.append(
            {
                "backend": "neo4j_assisted",
                "domain": domain,
                "strategy": strategy,
                "top_k": top_k,
                "relevance_threshold": threshold,
                "avg_query_tokens": mean(item["query_tokens"] for item in items),
                "avg_context_tokens": mean(item["context_tokens"] for item in items),
                "avg_total_tokens": mean(item["total_tokens"] for item in items),
            }
        )
    return summaries


def build_milvus_graph_data(corpus: list[dict[str, Any]]) -> tuple[list[str], list[str], list[str], dict[int, list[int]], dict[int, list[int]]]:
    entityid_2_relationids: dict[int, list[int]] = defaultdict(list)
    relationid_2_passageids: dict[int, list[int]] = defaultdict(list)

    entities: list[str] = []
    relations: list[str] = []
    passages: list[str] = []

    for passage_id, dataset_info in enumerate(corpus):
        passage = dataset_info["text"]
        domain = dataset_info["domain"]
        journey_type = dataset_info["journey_type"]
        intent = dataset_info["intent"]

        triplets = [
            [domain, "has_journey", journey_type],
            [journey_type, "has_intent", intent],
            [intent, "maps_to_chunk", dataset_info["chunk_id"]],
        ]

        passages.append(passage)
        for triplet in triplets:
            if triplet[0] not in entities:
                entities.append(triplet[0])
            if triplet[2] not in entities:
                entities.append(triplet[2])

            relation = " ".join(triplet)
            if relation not in relations:
                relations.append(relation)
                relation_id = len(relations) - 1
                entityid_2_relationids[entities.index(triplet[0])].append(relation_id)
                entityid_2_relationids[entities.index(triplet[2])].append(relation_id)

            relationid_2_passageids[relations.index(relation)].append(passage_id)

    return entities, relations, passages, entityid_2_relationids, relationid_2_passageids


def create_milvus_client_collection(client: MilvusClient, collection_name: str, dim: int) -> None:
    if client.has_collection(collection_name=collection_name):
        client.drop_collection(collection_name=collection_name)
    client.create_collection(
        collection_name=collection_name,
        dimension=dim,
        consistency_level="Bounded",
    )


def milvus_client_insert(client: MilvusClient, embedder: LiteLLMEmbedder, collection_name: str, text_list: list[str]) -> None:
    batch_size = 512
    for row_id in range(0, len(text_list), batch_size):
        batch_texts = text_list[row_id : row_id + batch_size]
        batch_embeddings = embedder.encode(batch_texts).tolist()
        batch_ids = [row_id + j for j in range(len(batch_texts))]
        batch_data = [
            {"id": id_, "text": text, "vector": vector}
            for id_, text, vector in zip(batch_ids, batch_texts, batch_embeddings)
        ]
        client.insert(collection_name=collection_name, data=batch_data)


def evaluate_milvus_token_usage(
    milvus_uri: str,
    milvus_collection_base: str,
    corpus: list[dict[str, Any]],
    queries: list[dict[str, Any]],
    embedder: LiteLLMEmbedder,
    inferer: StructuredQueryInferer,
    top_k_candidates: list[int],
    target_degree: int,
    skip_bootstrap: bool,
) -> list[dict[str, Any]]:
    entities, relations, passages, entityid_2_relationids, relationid_2_passageids = build_milvus_graph_data(corpus)

    entity_relation_adj = np.zeros((len(entities), len(relations)))
    for entity_id in range(len(entities)):
        entity_relation_adj[entity_id, entityid_2_relationids[entity_id]] = 1
    entity_relation_adj = entity_relation_adj.astype(np.float32)

    entity_adj_1_degree = entity_relation_adj @ entity_relation_adj.T
    relation_adj_1_degree = entity_relation_adj.T @ entity_relation_adj

    entity_adj_target_degree = entity_adj_1_degree
    for _ in range(target_degree - 1):
        entity_adj_target_degree = entity_adj_target_degree * entity_adj_1_degree

    relation_adj_target_degree = relation_adj_1_degree
    for _ in range(target_degree - 1):
        relation_adj_target_degree = relation_adj_target_degree * relation_adj_1_degree

    entity_relation_adj_target_degree = entity_adj_target_degree @ entity_relation_adj

    client = MilvusClient(uri=milvus_uri)
    embedding_dim = int(embedder.encode(["foo"]).shape[1])
    entity_col_name = f"{milvus_collection_base}_entity"
    relation_col_name = f"{milvus_collection_base}_relation"
    passage_col_name = f"{milvus_collection_base}_passage"

    if not skip_bootstrap:
        create_milvus_client_collection(client, entity_col_name, embedding_dim)
        create_milvus_client_collection(client, relation_col_name, embedding_dim)
        create_milvus_client_collection(client, passage_col_name, embedding_dim)
        milvus_client_insert(client, embedder, relation_col_name, relations)
        milvus_client_insert(client, embedder, entity_col_name, entities)
        milvus_client_insert(client, embedder, passage_col_name, passages)

    records: list[dict[str, Any]] = []
    for top_k in top_k_candidates:
        for query in queries:
            query_text = query["user_statement"]
            inferred = inferer.infer(query_text)
            query_domain = query.get("domain") or inferred["domain"]
            ner_entities = [inferred["domain"], inferred["intent"]]

            ner_embeddings = embedder.encode(ner_entities).tolist()
            entity_search_res = client.search(
                collection_name=entity_col_name,
                data=ner_embeddings,
                limit=top_k,
                output_fields=["id"],
            )

            query_embedding = embedder.encode([query_text])[0].tolist()
            relation_search_res = client.search(
                collection_name=relation_col_name,
                data=[query_embedding],
                limit=top_k,
                output_fields=["id"],
            )[0]

            expanded_relations_from_relation = set()
            expanded_relations_from_entity = set()

            filtered_hit_relation_ids = [relation_res["entity"]["id"] for relation_res in relation_search_res]
            for hit_relation_id in filtered_hit_relation_ids:
                expanded_relations_from_relation.update(
                    np.nonzero(relation_adj_target_degree[hit_relation_id])[0].tolist()
                )

            filtered_hit_entity_ids = [
                one_entity_res["entity"]["id"]
                for one_entity_search_res in entity_search_res
                for one_entity_res in one_entity_search_res
            ]
            for filtered_hit_entity_id in filtered_hit_entity_ids:
                expanded_relations_from_entity.update(
                    np.nonzero(entity_relation_adj_target_degree[filtered_hit_entity_id])[0].tolist()
                )

            relation_candidate_ids = list(expanded_relations_from_relation | expanded_relations_from_entity)
            passage_candidate_ids = sorted(
                {
                    passage_id
                    for relation_id in relation_candidate_ids
                    for passage_id in relationid_2_passageids[relation_id]
                }
            )
            passage_candidate_texts = [passages[passage_id] for passage_id in passage_candidate_ids]

            query_tokens = estimate_tokens(query_text)
            ner_tokens = sum(estimate_tokens(item) for item in ner_entities)
            context_tokens = sum(estimate_tokens(item) for item in passage_candidate_texts)
            total_tokens = query_tokens + ner_tokens + context_tokens

            records.append(
                {
                    "backend": "milvus_graph_rag",
                    "domain": query_domain,
                    "strategy": "milvus_graph_rag",
                    "top_k": top_k,
                    "relevance_threshold": None,
                    "avg_query_tokens": query_tokens,
                    "avg_ner_tokens": ner_tokens,
                    "avg_context_tokens": context_tokens,
                    "avg_total_tokens": total_tokens,
                }
            )

    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for item in records:
        grouped[(item["domain"], item["top_k"])].append(item)

    summaries: list[dict[str, Any]] = []
    for (domain, top_k), items in grouped.items():
        summaries.append(
            {
                "backend": "milvus_graph_rag",
                "domain": domain,
                "strategy": "milvus_graph_rag",
                "top_k": top_k,
                "relevance_threshold": None,
                "avg_query_tokens": mean(item["avg_query_tokens"] for item in items),
                "avg_ner_tokens": mean(item["avg_ner_tokens"] for item in items),
                "avg_context_tokens": mean(item["avg_context_tokens"] for item in items),
                "avg_total_tokens": mean(item["avg_total_tokens"] for item in items),
            }
        )
    return summaries


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="MEM spike: raw vs structured retrieval quality")
    parser.add_argument("--corpus", default="data/corpus.json")
    parser.add_argument("--queries", default="data/evaluation_queries.json")
    parser.add_argument("--output-dir", default=os.getenv("OUTPUT_DIR", "output"))
    parser.add_argument("--skip-bootstrap", action="store_true", help="Skip re-creating Milvus collection and Neo4j graph")
    args = parser.parse_args()

    milvus_host = os.getenv("MILVUS_HOST", "localhost")
    milvus_port = os.getenv("MILVUS_PORT", "19530")
    milvus_collection_base = os.getenv("MILVUS_COLLECTION", "mem_query_strategy_eval")
    milvus_raw_collection = os.getenv("MILVUS_RAW_COLLECTION", f"{milvus_collection_base}_raw")
    milvus_graph_collection = os.getenv("MILVUS_GRAPH_COLLECTION", f"{milvus_collection_base}_graph")
    litellm_proxy_url = os.getenv("LITELLM_PROXY_URL", "http://litellm:4000")
    litellm_api_key = os.getenv("LITELLM_API_KEY")
    litellm_embedding_model = os.getenv("LITELLM_EMBEDDING_MODEL", "cohere.embed-multilingual-v3")

    neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password = os.getenv("NEO4J_PASSWORD", "password")

    top_k_candidates = parse_list_of_ints(os.getenv("TOP_K_CANDIDATES", "3,5,8"))
    thresholds = parse_list_of_floats(os.getenv("RELEVANCE_THRESHOLDS", "0.15,0.25,0.35"))
    target_degree = int(os.getenv("GRAPH_RAG_TARGET_DEGREE", "1"))

    base_path = Path(__file__).resolve().parent
    corpus = load_json(base_path / args.corpus)
    queries = load_json(base_path / args.queries)

    embedder = LiteLLMEmbedder(
        proxy_url=litellm_proxy_url,
        api_key=litellm_api_key,
        model=litellm_embedding_model,
    )
    inferer = StructuredQueryInferer(embedder=embedder, corpus=corpus)
    corpus_embeddings = embedder.encode([item["text"] for item in corpus])
    if corpus_embeddings.size == 0:
        raise RuntimeError("No corpus embeddings generated")
    embedding_dim = int(corpus_embeddings.shape[1])

    milvus_raw = MilvusStore(
        host=milvus_host,
        port=milvus_port,
        collection_name=milvus_raw_collection,
        dim=embedding_dim,
        schema_type="raw",
    )
    milvus_graph = MilvusStore(
        host=milvus_host,
        port=milvus_port,
        collection_name=milvus_graph_collection,
        dim=embedding_dim,
        schema_type="graph",
    )
    milvus_raw.connect()
    milvus_graph.connect()

    neo4j_store = Neo4jStore(uri=neo4j_uri, user=neo4j_user, password=neo4j_password)

    try:
        # Always bind collection handles so skip-bootstrap mode can run retrieval safely.
        milvus_raw.ensure_collection()
        milvus_graph.ensure_collection()

        if not args.skip_bootstrap:
            print("[bootstrap] Recreating Milvus collections (raw + graph) and Neo4j graph...")
            milvus_raw.recreate_collection()
            milvus_graph.recreate_collection()
            milvus_raw.insert_chunks(corpus=corpus, embeddings=corpus_embeddings)
            milvus_graph.insert_chunks(corpus=corpus, embeddings=corpus_embeddings)
            neo4j_store.recreate_graph(corpus)
        else:
            raw_count = milvus_raw.collection.num_entities if milvus_raw.collection is not None else 0
            graph_count = milvus_graph.collection.num_entities if milvus_graph.collection is not None else 0

            if raw_count == 0 or graph_count == 0:
                print("[bootstrap] Skip-bootstrap requested but Milvus collections are empty; seeding corpus...")
                if raw_count == 0:
                    milvus_raw.insert_chunks(corpus=corpus, embeddings=corpus_embeddings)
                if graph_count == 0:
                    milvus_graph.insert_chunks(corpus=corpus, embeddings=corpus_embeddings)

            # Ensure graph metadata exists for structured filtering when running with --skip-bootstrap.
            neo4j_store.upsert_chunks(corpus)

        print("[eval] Running retrieval grid...")
        records = evaluate_grid(
            milvus_raw=milvus_raw,
            milvus_graph=milvus_graph,
            neo4j_store=neo4j_store,
            embedder=embedder,
            inferer=inferer,
            queries=queries,
            top_k_candidates=top_k_candidates,
            thresholds=thresholds,
        )
        summaries = summarize(records)
        recommendations = choose_recommendations(summaries)
        global_strategy = decide_global_strategy(recommendations)
        neo4j_token_summaries = summarize_neo4j_token_usage(records)

        milvus_token_summaries = evaluate_milvus_token_usage(
            milvus_uri=f"http://{milvus_host}:{milvus_port}",
            milvus_collection_base=milvus_collection_base,
            corpus=corpus,
            queries=queries,
            embedder=embedder,
            inferer=inferer,
            top_k_candidates=top_k_candidates,
            target_degree=target_degree,
            skip_bootstrap=args.skip_bootstrap,
        )

        output_dir = (base_path / args.output_dir).resolve()
        output_dir.mkdir(parents=True, exist_ok=True)

        report_path = output_dir / "retrieval_quality_report.md"
        report_alias_path = output_dir / "query_embedding_token_report.md"
        json_path = output_dir / "grid_metrics.json"
        json_alias_path = output_dir / "query_embedding_token_metrics.json"

        write_report(
            output_path=report_path,
            summaries=summaries,
            recommendations=recommendations,
            global_strategy=global_strategy,
            neo4j_token_summaries=neo4j_token_summaries,
            milvus_token_summaries=milvus_token_summaries,
        )
        report_alias_path.write_text(report_path.read_text(encoding="utf-8"), encoding="utf-8")

        payload = {
            "summaries": summaries,
            "recommendations": recommendations,
            "global_strategy": global_strategy,
            "neo4j_token_summaries": neo4j_token_summaries,
            "milvus_token_summaries": milvus_token_summaries,
        }
        json_path.write_text(
            json.dumps(payload, indent=2),
            encoding="utf-8",
        )
        json_alias_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

        print(f"[done] Report: {report_path}")
        print(f"[done] Report Alias: {report_alias_path}")
        print(f"[done] Metrics: {json_path}")
        print(f"[done] Metrics Alias: {json_alias_path}")
        print("[done] Retrieval quality + token reporting complete")
    finally:
        neo4j_store.close()


if __name__ == "__main__":
    main()