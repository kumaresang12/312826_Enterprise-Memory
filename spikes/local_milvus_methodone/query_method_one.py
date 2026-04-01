"""
query_method_one.py
-------------------
Query the local MethodOne Milvus Lite database with natural language.
Returns the top matching Standard Approaches by semantic similarity.

Usage:
    python query_method_one.py "We need to modernize our SAP ERP"
    python query_method_one.py "How do we implement Agentic AI?"
    python query_method_one.py  # launches interactive mode
"""

import sys
from pathlib import Path

import requests
from pymilvus import MilvusClient

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
OLLAMA_URL = "http://localhost:11434/api/embeddings"
OLLAMA_MODEL = "mxbai-embed-large"
EMBEDDING_DIM = 1024

DB_PATH = Path(__file__).resolve().parent / "method_one_local.db"
COLLECTION_NAME = "_emmethodone_guidelines_en_embeddings"
TOP_K = 5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def get_embedding(text: str) -> list[float]:
    resp = requests.post(
        OLLAMA_URL,
        json={"model": OLLAMA_MODEL, "prompt": text},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["embedding"]


def search(client: MilvusClient, query: str, top_k: int = TOP_K) -> list[dict]:
    query_vec = get_embedding(query)
    results = client.search(
        collection_name=COLLECTION_NAME,
        data=[query_vec],
        limit=top_k,
        output_fields=["document_id", "text", "metadata"],
        search_params={"metric_type": "IP", "params": {}},
    )
    return results[0]  # single query


def print_results(query: str, hits: list) -> None:
    print(f"\nQuery : \"{query}\"")
    print("=" * 70)
    for rank, hit in enumerate(hits, 1):
        slug = hit["entity"].get("document_id", "unknown")
        score = hit["distance"]
        text = hit["entity"].get("text", "")
        # First line of the summary is usually the title
        title_line = text.split("\n")[0].strip()
        print(f"\n#{rank}  [{score:.4f}]  {slug}")
        print(f"     {title_line[:120]}")
    print("\n" + "=" * 70)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    if not DB_PATH.exists():
        print(f"ERROR: Database not found at {DB_PATH}")
        print("       Run 'python import_method_one.py' first.")
        raise SystemExit(1)

    client = MilvusClient(str(DB_PATH))

    if len(sys.argv) > 1:
        # Single query from command line
        query = " ".join(sys.argv[1:])
        hits = search(client, query)
        print_results(query, hits)
    else:
        # Interactive mode
        print(f"\nMethodOne Local Search  (model: {OLLAMA_MODEL})")
        print("Type a query and press Enter. Ctrl+C to quit.\n")
        while True:
            try:
                query = input("Query> ").strip()
                if not query:
                    continue
                hits = search(client, query)
                print_results(query, hits)
            except KeyboardInterrupt:
                print("\nBye.")
                break

    client.close()
