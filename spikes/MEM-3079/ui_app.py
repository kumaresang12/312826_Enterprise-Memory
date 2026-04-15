from __future__ import annotations

import os
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

import numpy as np
import streamlit as st
from dotenv import load_dotenv
from pymilvus import MilvusClient
from scipy.sparse import csr_matrix

from run_spike import LiteLLMEmbedder, MilvusStore, Neo4jStore, estimate_tokens, precision_recall_mrr
from run_spike_milvus import build_graph_data, create_milvus_collection, milvus_insert


def split_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    cleaned = text.strip()
    if not cleaned:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(cleaned):
        end = min(start + chunk_size, len(cleaned))
        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(cleaned):
            break
        start = max(0, end - overlap)
    return chunks


def decode_file(file_name: str, content: bytes) -> str:
    suffix = Path(file_name).suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".log"}:
        return content.decode("utf-8", errors="ignore")
    return content.decode("utf-8", errors="ignore")


def read_json_file(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json_file(path: Path, payload: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def load_metrics_payload(output_dir: Path) -> dict[str, Any]:
    preferred = output_dir / "grid_metrics.json"
    fallback = output_dir / "query_embedding_token_metrics.json"
    target = preferred if preferred.exists() else fallback
    if not target.exists():
        return {}
    with target.open("r", encoding="utf-8") as handle:
        return json.load(handle)


@st.cache_resource
def get_clients() -> dict[str, Any]:
    load_dotenv()

    milvus_host = os.getenv("MILVUS_HOST", "localhost")
    milvus_port = os.getenv("MILVUS_PORT", "19530")
    milvus_uri = os.getenv("MILVUS_URI", f"http://{milvus_host}:{milvus_port}")
    milvus_collection_base = os.getenv("MILVUS_COLLECTION", "mem_query_strategy_eval")
    milvus_raw_collection = os.getenv("MILVUS_RAW_COLLECTION", f"{milvus_collection_base}_raw")
    milvus_graph_collection = os.getenv("MILVUS_GRAPH_COLLECTION", f"{milvus_collection_base}_graph")
    milvus_entity_collection = f"{milvus_collection_base}_entity"
    milvus_relation_collection = f"{milvus_collection_base}_relation"
    milvus_passage_collection = f"{milvus_collection_base}_passage"

    litellm_proxy_url = os.getenv("LITELLM_PROXY_URL", "http://litellm:4000")
    litellm_api_key = os.getenv("LITELLM_API_KEY")
    litellm_embedding_model = os.getenv("LITELLM_EMBEDDING_MODEL", "cohere.embed-multilingual-v3")

    neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    neo4j_user = os.getenv("NEO4J_USER", "neo4j")
    neo4j_password = os.getenv("NEO4J_PASSWORD", "password")

    embedder = LiteLLMEmbedder(
        proxy_url=litellm_proxy_url,
        api_key=litellm_api_key,
        model=litellm_embedding_model,
    )

    warmup = embedder.encode(["warmup"])
    if warmup.size == 0:
        raise RuntimeError("Unable to initialize embedding dimension")
    embedding_dim = int(warmup.shape[1])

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
    milvus_raw.ensure_collection()
    milvus_graph.ensure_collection()

    neo4j_store = Neo4jStore(uri=neo4j_uri, user=neo4j_user, password=neo4j_password)
    milvus_client = MilvusClient(uri=milvus_uri)

    return {
        "embedder": embedder,
        "milvus_raw": milvus_raw,
        "milvus_graph": milvus_graph,
        "milvus_client": milvus_client,
        "milvus_entity_collection": milvus_entity_collection,
        "milvus_relation_collection": milvus_relation_collection,
        "milvus_passage_collection": milvus_passage_collection,
        "neo4j": neo4j_store,
    }


def main() -> None:
    st.set_page_config(page_title="MEM Spike UI", layout="wide")
    st.title("MEM Spike UI - Ingest and Retrieve (Raw / Graph)")

    clients = get_clients()
    embedder: LiteLLMEmbedder = clients["embedder"]
    milvus_raw: MilvusStore = clients["milvus_raw"]
    milvus_graph: MilvusStore = clients["milvus_graph"]
    milvus_client: MilvusClient = clients["milvus_client"]
    milvus_entity_collection: str = clients["milvus_entity_collection"]
    milvus_relation_collection: str = clients["milvus_relation_collection"]
    milvus_passage_collection: str = clients["milvus_passage_collection"]
    neo4j_store: Neo4jStore = clients["neo4j"]

    local_graph_store = Path(__file__).resolve().parent / "output" / "milvus_graph_ui_docs.json"

    output_dir = Path(__file__).resolve().parent / "output"
    tab_ingest, tab_retrieve, tab_report = st.tabs(["Ingestion", "Retrieval", "Report & Recommendations"])

    with tab_ingest:
        st.subheader("Upload File for Ingestion")
        backend = st.selectbox("Backend", ["neo4j", "milvus"], key="ingest_backend")
        method = "graph"
        if backend == "neo4j":
            method = st.selectbox("Method", ["raw", "graph"], key="ingest_method")
        else:
            st.caption("Milvus-based mode uses entity/relation/passage collections for graph-rag retrieval.")
        uploaded_file = st.file_uploader("Upload text file", type=["txt", "md", "csv", "json", "log"])

        col_a, col_b = st.columns(2)
        with col_a:
            chunk_size = st.number_input("Chunk size (chars)", min_value=300, max_value=5000, value=1200, step=100)
        with col_b:
            overlap = st.number_input("Chunk overlap (chars)", min_value=0, max_value=1000, value=200, step=50)

        domain = ""
        journey_type = ""
        intent = ""
        if method == "graph" or backend == "milvus":
            col1, col2, col3 = st.columns(3)
            with col1:
                domain = st.text_input("Domain", value="it")
            with col2:
                journey_type = st.text_input("Journey Type", value="access_management")
            with col3:
                intent = st.text_input("Intent", value="general_query")

        if st.button("Ingest File", type="primary"):
            if uploaded_file is None:
                st.error("Please upload a file.")
            else:
                content = decode_file(uploaded_file.name, uploaded_file.getvalue())
                chunks = split_text(content, int(chunk_size), int(overlap))
                if not chunks:
                    st.error("Uploaded file is empty after decoding.")
                else:
                    docs: list[dict[str, Any]] = []
                    for index, text in enumerate(chunks):
                        chunk_id = f"{uploaded_file.name}_{index}_{uuid4().hex[:8]}"
                        docs.append(
                            {
                                "chunk_id": chunk_id,
                                "text": text,
                                "domain": domain.strip() or "unknown",
                                "journey_type": journey_type.strip() or "unknown",
                                "intent": intent.strip() or "unknown",
                            }
                        )

                    embeddings = embedder.encode([item["text"] for item in docs])

                    if backend == "neo4j":
                        if method == "raw":
                            milvus_raw.insert_chunks(docs, embeddings)
                            st.success(f"Ingested {len(docs)} chunks into RAW collection.")
                        else:
                            milvus_graph.insert_chunks(docs, embeddings)
                            neo4j_store.upsert_chunks(docs)
                            st.success(f"Ingested {len(docs)} chunks into GRAPH collection and Neo4j.")
                    else:
                        current_docs = read_json_file(local_graph_store)
                        current_docs.extend(docs)
                        write_json_file(local_graph_store, current_docs)

                        entities, relations, passages, _, _ = build_graph_data(current_docs)
                        embedding_dim = int(embeddings.shape[1])

                        create_milvus_collection(milvus_client, milvus_entity_collection, embedding_dim)
                        create_milvus_collection(milvus_client, milvus_relation_collection, embedding_dim)
                        create_milvus_collection(milvus_client, milvus_passage_collection, embedding_dim)

                        milvus_insert(milvus_client, embedder, milvus_relation_collection, relations)
                        milvus_insert(milvus_client, embedder, milvus_entity_collection, entities)
                        milvus_insert(milvus_client, embedder, milvus_passage_collection, passages)

                        st.success(
                            f"Ingested {len(docs)} chunks into Milvus Graph-RAG collections. "
                            f"Total indexed docs: {len(current_docs)}"
                        )

                    st.write({"chunks": len(docs), "file": uploaded_file.name, "method": method, "backend": backend})

    with tab_retrieve:
        st.subheader("Retrieve Chunks")
        backend = st.selectbox("Backend", ["neo4j", "milvus"], key="retrieve_backend")
        method = "graph"
        if backend == "neo4j":
            method = st.selectbox("Method", ["raw", "graph"], key="retrieve_method")
        else:
            st.caption("Milvus-based mode uses entity/relation/passage graph expansion retrieval.")

        query_text = st.text_area("Query", value="")
        top_k = st.slider("top_k", min_value=1, max_value=20, value=5)
        relevance_threshold = st.slider("relevance_threshold", min_value=0.0, max_value=1.0, value=0.25, step=0.05)
        target_degree = st.slider("target_degree", min_value=1, max_value=3, value=1)

        domain = ""
        journey_type = ""
        intent = ""
        if method == "graph" or backend == "milvus":
            col1, col2, col3 = st.columns(3)
            with col1:
                domain = st.text_input("Domain", value="it", key="retrieve_domain")
            with col2:
                journey_type = st.text_input("Journey Type", value="access_management", key="retrieve_journey")
            with col3:
                intent = st.text_input("Intent", value="general_query", key="retrieve_intent")

        expected_chunk_ids = st.text_input(
            "Expected relevant chunk_ids (comma separated, optional for quality metrics)",
            value="",
        )

        if st.button("Retrieve", type="primary"):
            if not query_text.strip():
                st.error("Please provide a query.")
            else:
                if backend == "neo4j":
                    candidate_ids = None
                    search_query_text = query_text
                    user_query_tokens = estimate_tokens(query_text)
                    if method == "graph":
                        candidate_ids = neo4j_store.get_candidate_chunk_ids(
                            domain=domain.strip(),
                            journey_type=journey_type.strip(),
                            intent=intent.strip(),
                        )
                        search_query_text = f"{intent.strip()} {journey_type.strip()} {domain.strip()}"

                    query_embedding_tokens = estimate_tokens(search_query_text)
                    col_t1, col_t2 = st.columns(2)
                    with col_t1:
                        st.metric("Embedding Tokens Used", query_embedding_tokens)
                    with col_t2:
                        st.metric("User Query Tokens", user_query_tokens)
                    st.info(
                        f"Embedding input text ({method} mode): "
                        f"{search_query_text[:120]}{'...' if len(search_query_text) > 120 else ''}"
                    )

                    query_vector = embedder.encode([search_query_text])[0]
                    store = milvus_raw if method == "raw" else milvus_graph
                    hits = store.search(query_vector, int(top_k), candidate_chunk_ids=candidate_ids)

                    if method == "graph" and candidate_ids is not None:
                        st.caption(f"Graph candidate ids: {len(candidate_ids)}")

                    if not hits:
                        st.warning("No results found.")
                    else:
                        filtered_hits = [hit for hit in hits if hit.score >= float(relevance_threshold)]
                        context_tokens = sum(estimate_tokens(hit.text) for hit in filtered_hits)
                        total_tokens = query_embedding_tokens + context_tokens

                        col_m1, col_m2, col_m3 = st.columns(3)
                        with col_m1:
                            st.metric("Retrieved Chunks (post-threshold)", len(filtered_hits))
                        with col_m2:
                            st.metric("Context Frame Tokens", context_tokens)
                        with col_m3:
                            st.metric("Total Tokens (query+context)", total_tokens)

                        expected_ids = {item.strip() for item in expected_chunk_ids.split(",") if item.strip()}
                        if expected_ids:
                            precision, recall, mrr, _ = precision_recall_mrr(
                                hits=hits,
                                relevant_chunk_ids=expected_ids,
                                relevance_threshold=float(relevance_threshold),
                            )
                            col_q1, col_q2, col_q3 = st.columns(3)
                            with col_q1:
                                st.metric("Precision", f"{precision:.3f}")
                            with col_q2:
                                st.metric("Recall", f"{recall:.3f}")
                            with col_q3:
                                st.metric("MRR", f"{mrr:.3f}")

                        rows = [
                            {
                                "rank": idx + 1,
                                "chunk_id": hit.chunk_id,
                                "score": round(hit.score, 4),
                                "domain": hit.domain,
                                "text": hit.text,
                            }
                            for idx, hit in enumerate(filtered_hits if filtered_hits else hits)
                        ]
                        st.dataframe(rows, use_container_width=True)
                else:
                    ner_text_1 = domain.strip() or "unknown"
                    ner_text_2 = intent.strip() or "unknown"
                    query_embedding_tokens = estimate_tokens(query_text)
                    ner_embedding_tokens = estimate_tokens(ner_text_1) + estimate_tokens(ner_text_2)
                    total_embedding_tokens = query_embedding_tokens + ner_embedding_tokens

                    col_t1, col_t2, col_t3 = st.columns(3)
                    with col_t1:
                        st.metric("Total Embedding Tokens", total_embedding_tokens)
                    with col_t2:
                        st.metric("Query Tokens", query_embedding_tokens)
                    with col_t3:
                        st.metric("NER Tokens", ner_embedding_tokens)

                    current_docs = read_json_file(local_graph_store)
                    if not current_docs:
                        st.error("No Milvus graph-rag documents indexed from UI ingestion yet.")
                    else:
                        entities, relations, passages, entityid_2_relationids, relationid_2_passageids = build_graph_data(current_docs)

                        query_ner_list = [domain.strip() or "unknown", intent.strip() or "unknown"]
                        query_ner_embeddings = embedder.encode(query_ner_list).tolist()
                        entity_search_res = milvus_client.search(
                            collection_name=milvus_entity_collection,
                            data=query_ner_embeddings,
                            limit=int(top_k),
                            output_fields=["id"],
                        )

                        query_embedding = embedder.encode([query_text])[0].tolist()
                        relation_search_res = milvus_client.search(
                            collection_name=milvus_relation_collection,
                            data=[query_embedding],
                            limit=int(top_k),
                            output_fields=["id"],
                        )[0]

                        entity_relation_adj = np.zeros((len(entities), len(relations)))
                        for entity_id in range(len(entities)):
                            entity_relation_adj[entity_id, entityid_2_relationids[entity_id]] = 1

                        entity_relation_adj = csr_matrix(entity_relation_adj)
                        entity_adj_1_degree = entity_relation_adj @ entity_relation_adj.T
                        relation_adj_1_degree = entity_relation_adj.T @ entity_relation_adj

                        entity_adj_target_degree = entity_adj_1_degree
                        for _ in range(int(target_degree) - 1):
                            entity_adj_target_degree = entity_adj_target_degree * entity_adj_1_degree

                        relation_adj_target_degree = relation_adj_1_degree
                        for _ in range(int(target_degree) - 1):
                            relation_adj_target_degree = relation_adj_target_degree * relation_adj_1_degree

                        entity_relation_adj_target_degree = entity_adj_target_degree @ entity_relation_adj

                        expanded_relations_from_relation = set()
                        expanded_relations_from_entity = set()

                        filtered_hit_relation_ids = [relation_res["entity"]["id"] for relation_res in relation_search_res]
                        for hit_relation_id in filtered_hit_relation_ids:
                            expanded_relations_from_relation.update(
                                relation_adj_target_degree[hit_relation_id].nonzero()[1].tolist()
                            )

                        filtered_hit_entity_ids = [
                            one_entity_res["entity"]["id"]
                            for one_entity_search_res in entity_search_res
                            for one_entity_res in one_entity_search_res
                        ]
                        for filtered_hit_entity_id in filtered_hit_entity_ids:
                            expanded_relations_from_entity.update(
                                entity_relation_adj_target_degree[filtered_hit_entity_id].nonzero()[1].tolist()
                            )

                        relation_candidate_ids = list(expanded_relations_from_relation | expanded_relations_from_entity)
                        relation_candidate_texts = [relations[relation_id] for relation_id in relation_candidate_ids]
                        passage_candidate_ids = sorted(
                            {
                                passage_id
                                for relation_id in relation_candidate_ids
                                for passage_id in relationid_2_passageids[relation_id]
                            }
                        )
                        passage_candidate_texts = [passages[passage_id] for passage_id in passage_candidate_ids]

                        context_tokens = sum(estimate_tokens(item) for item in passage_candidate_texts)
                        total_tokens = total_embedding_tokens + context_tokens
                        col_m1, col_m2 = st.columns(2)
                        with col_m1:
                            st.metric("Context Frame Tokens", context_tokens)
                        with col_m2:
                            st.metric("Total Tokens (query+NER+context)", total_tokens)

                        st.caption(f"Relation candidates: {len(relation_candidate_texts)} | Passage candidates: {len(passage_candidate_texts)}")
                        st.markdown("**Relation Chunks**")
                        st.dataframe(
                            [{"rank": idx + 1, "relation_chunk": text} for idx, text in enumerate(relation_candidate_texts)],
                            use_container_width=True,
                        )
                        st.markdown("**Passage Chunks**")
                        st.dataframe(
                            [{"rank": idx + 1, "passage_chunk": text} for idx, text in enumerate(passage_candidate_texts)],
                            use_container_width=True,
                        )

    with tab_report:
        st.subheader("Acceptance Criteria Coverage")
        metrics_payload = load_metrics_payload(output_dir)
        if not metrics_payload:
            st.warning("No metrics file found yet. Run the evaluator first to generate report artifacts.")
        else:
            recommendations = metrics_payload.get("recommendations", {})
            summaries = metrics_payload.get("summaries", [])
            global_strategy = metrics_payload.get("global_strategy", "unknown")

            st.success("Coverage: quality comparison, token usage for context frame assembly, and domain-level recommendations are available.")
            st.write(f"Recommended global query strategy: **{global_strategy}**")

            if recommendations:
                st.markdown("**Recommended strategy / top_k / relevance_threshold per domain**")
                rec_rows = []
                for domain in sorted(recommendations.keys()):
                    row = recommendations[domain]
                    rec_rows.append(
                        {
                            "domain": domain,
                            "strategy": row.get("strategy"),
                            "top_k": row.get("top_k"),
                            "relevance_threshold": row.get("relevance_threshold"),
                            "f1": round(float(row.get("f1", 0.0)), 3),
                            "mrr": round(float(row.get("avg_mrr", 0.0)), 3),
                            "avg_context_tokens": round(float(row.get("avg_context_tokens", 0.0)), 1),
                        }
                    )
                st.dataframe(rec_rows, use_container_width=True)

            if summaries:
                st.markdown("**Raw vs Structured best quality rows by domain**")
                by_domain_strategy: dict[tuple[str, str], dict[str, Any]] = {}
                for row in sorted(summaries, key=lambda item: item.get("score", 0.0), reverse=True):
                    key = (row.get("domain"), row.get("strategy"))
                    if key not in by_domain_strategy:
                        by_domain_strategy[key] = row

                compare_rows = []
                domains = sorted({item.get("domain") for item in summaries})
                for domain in domains:
                    raw_row = by_domain_strategy.get((domain, "raw"), {})
                    structured_row = by_domain_strategy.get((domain, "structured"), {})
                    compare_rows.append(
                        {
                            "domain": domain,
                            "raw_f1": round(float(raw_row.get("f1", 0.0)), 3),
                            "structured_f1": round(float(structured_row.get("f1", 0.0)), 3),
                            "raw_mrr": round(float(raw_row.get("avg_mrr", 0.0)), 3),
                            "structured_mrr": round(float(structured_row.get("avg_mrr", 0.0)), 3),
                            "raw_context_tokens": round(float(raw_row.get("avg_context_tokens", 0.0)), 1),
                            "structured_context_tokens": round(float(structured_row.get("avg_context_tokens", 0.0)), 1),
                        }
                    )
                st.dataframe(compare_rows, use_container_width=True)


if __name__ == "__main__":
    main()