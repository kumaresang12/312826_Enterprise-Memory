from __future__ import annotations

import argparse
import importlib
import json
import os
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from dotenv import load_dotenv
from pymilvus import MilvusClient
from scipy.sparse import csr_matrix
from tqdm import tqdm

from run_spike import LiteLLMEmbedder

def load_json(path: Path) -> list[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def parse_list_of_ints(raw: str) -> list[int]:
    return [int(value.strip()) for value in raw.split(",") if value.strip()]


def extract_query_entities(query: str, nlp: Any, fallback_entities: list[str]) -> list[str]:
    doc = nlp(query)
    entities = [ent.text.strip() for ent in doc.ents if ent.text and ent.text.strip()]
    deduped: list[str] = []
    for item in entities:
        if item not in deduped:
            deduped.append(item)
    return deduped if deduped else fallback_entities


def build_graph_data(corpus: list[dict[str, Any]]):
    entityid_2_relationids = defaultdict(list)
    relationid_2_passageids = defaultdict(list)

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


def create_milvus_collection(milvus_client: MilvusClient, collection_name: str, embedding_dim: int) -> None:
    if milvus_client.has_collection(collection_name=collection_name):
        milvus_client.drop_collection(collection_name=collection_name)
    milvus_client.create_collection(
        collection_name=collection_name,
        dimension=embedding_dim,
        consistency_level="Bounded",
    )


def milvus_insert(
    milvus_client: MilvusClient,
    embedder: LiteLLMEmbedder,
    collection_name: str,
    text_list: list[str],
) -> None:
    batch_size = 512
    for row_id in tqdm(range(0, len(text_list), batch_size), desc=f"Inserting {collection_name}"):
        batch_texts = text_list[row_id : row_id + batch_size]
        batch_embeddings = embedder.encode(batch_texts).tolist()

        batch_ids = [row_id + j for j in range(len(batch_texts))]
        batch_data = [
            {
                "id": id_,
                "text": text,
                "vector": vector,
            }
            for id_, text, vector in zip(batch_ids, batch_texts, batch_embeddings)
        ]
        milvus_client.insert(
            collection_name=collection_name,
            data=batch_data,
        )


def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="MEM spike (Milvus graph-rag retrieval only)")
    parser.add_argument("--corpus", default="data/corpus.json")
    parser.add_argument("--queries", default="data/evaluation_queries.json")
    parser.add_argument("--query-id", default="", help="Optional query_id to run a single query")
    parser.add_argument("--skip-bootstrap", action="store_true", help="Skip recreating collections and re-ingesting")
    args = parser.parse_args()

    milvus_host = os.getenv("MILVUS_HOST", "localhost")
    milvus_port = os.getenv("MILVUS_PORT", "19530")
    milvus_uri = os.getenv("MILVUS_URI", f"http://{milvus_host}:{milvus_port}")
    milvus_collection_base = os.getenv("MILVUS_COLLECTION", "mem_query_strategy_eval")

    litellm_proxy_url = os.getenv("LITELLM_PROXY_URL", "http://litellm:4000")
    litellm_api_key = os.getenv("LITELLM_API_KEY")
    litellm_embedding_model = os.getenv("LITELLM_EMBEDDING_MODEL", "cohere.embed-multilingual-v3")

    top_k_candidates = parse_list_of_ints(os.getenv("TOP_K_CANDIDATES", "3,5,8"))
    top_k = top_k_candidates[0] if top_k_candidates else 3
    target_degree = int(os.getenv("GRAPH_RAG_TARGET_DEGREE", "1"))

    base_path = Path(__file__).resolve().parent
    corpus = load_json(base_path / args.corpus)
    queries = load_json(base_path / args.queries)
    if args.query_id:
        queries = [item for item in queries if item.get("query_id") == args.query_id]
    if not queries:
        raise RuntimeError("No queries available to run. Check --query-id or input file.")

    milvus_client = MilvusClient(uri=milvus_uri)
    try:
        spacy_module = importlib.import_module("spacy")
        nlp = spacy_module.load("en_core_web_sm")
    except Exception as error:
        raise RuntimeError(
            "spaCy model 'en_core_web_sm' is required. Install via: python -m spacy download en_core_web_sm"
        ) from error

    embedder = LiteLLMEmbedder(
        proxy_url=litellm_proxy_url,
        api_key=litellm_api_key,
        model=litellm_embedding_model,
    )

    entities, relations, passages, entityid_2_relationids, relationid_2_passageids = build_graph_data(corpus)

    embedding_dim = int(embedder.encode(["foo"]).shape[1])

    entity_col_name = f"{milvus_collection_base}_entity"
    relation_col_name = f"{milvus_collection_base}_relation"
    passage_col_name = f"{milvus_collection_base}_passage"

    if not args.skip_bootstrap:
        create_milvus_collection(milvus_client, entity_col_name, embedding_dim)
        create_milvus_collection(milvus_client, relation_col_name, embedding_dim)
        create_milvus_collection(milvus_client, passage_col_name, embedding_dim)

        milvus_insert(milvus_client, embedder, relation_col_name, relations)
        milvus_insert(milvus_client, embedder, entity_col_name, entities)
        milvus_insert(milvus_client, embedder, passage_col_name, passages)

    print("\n=== Milvus Graph RAG Retrieval (run_spike-aligned inputs) ===")
    print(f"Milvus URI: {milvus_uri}")
    print(f"LiteLLM proxy: {litellm_proxy_url}")
    print(f"LiteLLM embedding model: {litellm_embedding_model}")
    print(f"top_k: {top_k}")
    print(f"target_degree: {target_degree}")

    entity_relation_adj = np.zeros((len(entities), len(relations)))
    for entity_id in range(len(entities)):
        entity_relation_adj[entity_id, entityid_2_relationids[entity_id]] = 1

    entity_relation_adj = csr_matrix(entity_relation_adj)
    entity_adj_1_degree = entity_relation_adj @ entity_relation_adj.T
    relation_adj_1_degree = entity_relation_adj.T @ entity_relation_adj

    entity_adj_target_degree = entity_adj_1_degree
    for _ in range(target_degree - 1):
        entity_adj_target_degree = entity_adj_target_degree * entity_adj_1_degree

    relation_adj_target_degree = relation_adj_1_degree
    for _ in range(target_degree - 1):
        relation_adj_target_degree = relation_adj_target_degree * relation_adj_1_degree

    entity_relation_adj_target_degree = entity_adj_target_degree @ entity_relation_adj

    for query_info in queries:
        query = query_info["user_statement"]
        fallback_entities = [
            query_info.get("domain", ""),
            query_info.get("intent", ""),
        ]
        fallback_entities = [item for item in fallback_entities if item]
        if not fallback_entities:
            fallback_entities = ["general", "query"]
        query_ner_list = extract_query_entities(query=query, nlp=nlp, fallback_entities=fallback_entities)

        query_ner_embeddings = embedder.encode(query_ner_list).tolist()
        entity_search_res = milvus_client.search(
            collection_name=entity_col_name,
            data=query_ner_embeddings,
            limit=top_k,
            output_fields=["id"],
        )

        query_embedding = embedder.encode([query])[0].tolist()
        relation_search_res = milvus_client.search(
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

        print("\n--- Query Result ---")
        print(f"query_id: {query_info.get('query_id')}")
        print(f"query: {query}")
        print(f"NER entities: {query_ner_list}")
        print(f"Relation candidates: {len(relation_candidate_ids)}")
        print(f"Passage candidates: {len(passage_candidate_ids)}")
        print("Relation chunks:")
        for item in relation_candidate_texts:
            print(f"- {item}")
        print("Passage chunks:")
        for item in passage_candidate_texts:
            print(f"- {item}")

    print("\n[done] Retrieval chunks generated for all selected queries.")


if __name__ == "__main__":
    main()
