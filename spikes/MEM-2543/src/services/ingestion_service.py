"""Pipeline orchestration: prepare chunks and (when credentials available) embed + insert."""

import json
import logging
from pathlib import Path

import networkx as nx
from pymilvus import MilvusClient

from src.configuration.config import (
    COLLECTION_METHODS,
    COLLECTION_STANDARD_APPROACHES,
    DATA_DIR,
    EMBEDDING_BATCH_SIZE,
    STAGING_DIR,
)
from src.schema.models import IngestionSummary, PreparedChunk
from src.services.data_parsing_service import parse_all_deliverables, parse_all_methods
from src.services.embedding_service import generate_embeddings_batched
from src.services.graph_extraction import extract_graph, save_graph
from src.services.graph_service import (
    build_graph_metadata_lookup,
    get_graph_stats,
    load_graph,
    reset_cache,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Chunk preparation
# ---------------------------------------------------------------------------

def prepare_method_chunks(data_dir: Path, G: nx.MultiDiGraph) -> list[PreparedChunk]:
    """Build graph metadata lookup and parse all method files."""
    meta = build_graph_metadata_lookup(G)
    return parse_all_methods(data_dir, meta)


def prepare_deliverable_chunks(data_dir: Path, G: nx.MultiDiGraph) -> list[PreparedChunk]:
    """Build graph metadata lookup and parse all deliverable files."""
    meta = build_graph_metadata_lookup(G)
    return parse_all_deliverables(data_dir, meta)


def prepare_sa_records(G: nx.MultiDiGraph) -> list[dict]:
    """Gather Standard Approach data from graph nodes and edges."""
    records = []
    for nid, attrs in G.nodes(data=True):
        if attrs.get("bundle") != "standard_approach":
            continue

        sa_title = attrs.get("title", "")
        sa_url = attrs.get("url", "")

        # Find methods in this SA
        method_nids = set()
        method_groups = set()
        phases = set()
        for source, target, data in G.edges(data=True):
            if target == nid and data.get("edge_type") == "has_standard_approach":
                src_attrs = G.nodes.get(source, {})
                if src_attrs.get("bundle") == "method":
                    method_nids.add(source)
                    for mg in src_attrs.get("method_groups", []) or []:
                        method_groups.add(mg)

        # Find phases for methods in this SA
        for m_nid in method_nids:
            for _, target, data in G.out_edges(m_nid, data=True):
                if data.get("edge_type") == "in_phase":
                    phase_title = G.nodes.get(target, {}).get("title", "")
                    if phase_title:
                        phases.add(phase_title)

        # Build text summary for embedding
        text_parts = [sa_title]
        if method_groups:
            text_parts.append(f"Method groups: {', '.join(sorted(method_groups))}")
        if phases:
            text_parts.append(f"Phases: {', '.join(sorted(phases))}")
        text_parts.append(f"Contains {len(method_nids)} methods")
        text = ". ".join(text_parts)

        records.append({
            "sa_id": str(nid),
            "title": sa_title,
            "text": text,
            "url": sa_url,
            "phases": sorted(phases),
            "method_count": len(method_nids),
            "method_groups": sorted(method_groups),
        })

    logger.info("Prepared %d SA records", len(records))
    return records


# ---------------------------------------------------------------------------
# JSONL staging
# ---------------------------------------------------------------------------

def save_prepared_chunks(chunks: list[PreparedChunk], output_path: Path) -> None:
    """Write prepared chunks to JSONL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        for chunk in chunks:
            f.write(chunk.model_dump_json() + "\n")
    logger.info("Saved %d chunks to %s", len(chunks), output_path)


def load_prepared_chunks(input_path: Path) -> list[PreparedChunk]:
    """Read PreparedChunks from JSONL file."""
    chunks = []
    with open(input_path) as f:
        for line in f:
            line = line.strip()
            if line:
                chunks.append(PreparedChunk.model_validate_json(line))
    logger.info("Loaded %d chunks from %s", len(chunks), input_path)
    return chunks


def save_sa_records(records: list[dict], output_path: Path) -> None:
    """Write SA records to JSONL file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w") as f:
        for record in records:
            f.write(json.dumps(record) + "\n")
    logger.info("Saved %d SA records to %s", len(records), output_path)


def load_sa_records(input_path: Path) -> list[dict]:
    """Read SA records from JSONL file."""
    records = []
    with open(input_path) as f:
        for line in f:
            line = line.strip()
            if line:
                records.append(json.loads(line))
    return records


# ---------------------------------------------------------------------------
# Pipeline: prepare (no credentials needed)
# ---------------------------------------------------------------------------

def run_prepare_pipeline(
    data_dir: Path | None = None,
    staging_dir: Path | None = None,
) -> IngestionSummary:
    """Extract graph, prepare all chunks, save staging files.

    This runs without AWS credentials.
    """
    data_dir = data_dir or DATA_DIR
    staging_dir = staging_dir or STAGING_DIR
    staging_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: Extract graph
    logger.info("Extracting graph from raw JSON...")
    G = extract_graph(data_dir)
    graph_path = staging_dir / "spike_graph.gpickle"
    save_graph(G, graph_path)

    # Reset cache so graph_service picks up the new graph
    reset_cache()

    stats = get_graph_stats(G)

    # Step 2: Build metadata lookup (once, shared by methods + deliverables)
    meta = build_graph_metadata_lookup(G)

    # Step 3: Parse methods
    logger.info("Parsing method files...")
    method_chunks = parse_all_methods(data_dir, meta)
    methods_path = staging_dir / "methods_prepared.jsonl"
    save_prepared_chunks(method_chunks, methods_path)

    # Step 4: Parse deliverables
    logger.info("Parsing deliverable files...")
    deliverable_chunks = parse_all_deliverables(data_dir, meta)
    deliverables_path = staging_dir / "deliverables_prepared.jsonl"
    save_prepared_chunks(deliverable_chunks, deliverables_path)

    # Step 5: Prepare SA records
    logger.info("Preparing SA records...")
    sa_records = prepare_sa_records(G)
    sa_path = staging_dir / "sa_prepared.jsonl"
    save_sa_records(sa_records, sa_path)

    staging_files = [str(methods_path), str(deliverables_path), str(sa_path), str(graph_path)]

    # Count unique methods/deliverables parsed
    method_nids = {c.nid for c in method_chunks}
    deliverable_nids = {c.nid for c in deliverable_chunks}

    summary = IngestionSummary(
        methods_parsed=len(method_nids),
        deliverables_parsed=len(deliverable_nids),
        method_chunks=len(method_chunks),
        deliverable_chunks=len(deliverable_chunks),
        graph_nodes=stats["total_nodes"],
        graph_edges=stats["total_edges"],
        staging_files=staging_files,
    )

    logger.info(
        "Prepare pipeline complete: %d method chunks, %d deliverable chunks, %d SA records",
        len(method_chunks),
        len(deliverable_chunks),
        len(sa_records),
    )
    return summary


# ---------------------------------------------------------------------------
# Pipeline: embed + insert (needs credentials)
# ---------------------------------------------------------------------------

def embed_and_insert(
    chunks: list[PreparedChunk],
    client: MilvusClient,
    collection_name: str,
    batch_size: int = EMBEDDING_BATCH_SIZE,
) -> int:
    """Generate embeddings for chunks and insert into Milvus.

    REQUIRES AWS credentials for embedding generation.
    """
    if not chunks:
        return 0

    texts = [c.text for c in chunks]
    logger.info("Generating embeddings for %d chunks...", len(texts))
    embeddings = generate_embeddings_batched(texts, batch_size=batch_size)

    # Build insertion data
    data = []
    for chunk, embedding in zip(chunks, embeddings):
        record = chunk.model_dump()
        record["dense_vector"] = embedding
        # Remove 'text' key collision — it's already in the schema
        data.append(record)

    # Insert in batches
    total_inserted = 0
    insert_batch = 500
    for i in range(0, len(data), insert_batch):
        batch = data[i : i + insert_batch]
        client.insert(collection_name=collection_name, data=batch)
        total_inserted += len(batch)
        logger.info("Inserted %d/%d records into '%s'", total_inserted, len(data), collection_name)

    return total_inserted


def run_embed_pipeline(
    client: MilvusClient,
    staging_dir: Path | None = None,
) -> dict:
    """Read staging files, embed, and insert into Milvus.

    REQUIRES AWS credentials.
    """
    staging_dir = staging_dir or STAGING_DIR
    results = {}

    # Methods + deliverables → methods collection
    for name, filename in [
        ("methods", "methods_prepared.jsonl"),
        ("deliverables", "deliverables_prepared.jsonl"),
    ]:
        path = staging_dir / filename
        if not path.exists():
            results[name] = {"error": f"Staging file not found: {path}"}
            continue
        chunks = load_prepared_chunks(path)
        count = embed_and_insert(chunks, client, COLLECTION_METHODS)
        results[name] = {"inserted": count}

    # Standard approaches
    sa_path = staging_dir / "sa_prepared.jsonl"
    if sa_path.exists():
        sa_records = load_sa_records(sa_path)
        texts = [r["text"] for r in sa_records]
        logger.info("Generating embeddings for %d SA records...", len(texts))
        embeddings = generate_embeddings_batched(texts)
        data = []
        for record, embedding in zip(sa_records, embeddings):
            record["dense_vector"] = embedding
            data.append(record)
        if data:
            client.insert(collection_name=COLLECTION_STANDARD_APPROACHES, data=data)
        results["standard_approaches"] = {"inserted": len(data)}
    else:
        results["standard_approaches"] = {"error": f"Staging file not found: {sa_path}"}

    return results
