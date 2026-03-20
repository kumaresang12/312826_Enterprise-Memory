import logging

import requests

from src.configuration.config import (
    API_BASE_URL,
    API_KEY,
    EMBEDDING_BATCH_SIZE,
    EMBEDDING_MAX_CHARS,
    EMBEDDING_MODEL,
)

logger = logging.getLogger(__name__)


def generate_embeddings(
    texts: list[str],
    model: str = EMBEDDING_MODEL,
    proxy_url: str = API_BASE_URL,
    api_key: str = API_KEY,
) -> list[list[float]]:
    """Generate embeddings via OpenAI-compatible HTTP endpoint (OpenAI or LiteLLM proxy)."""
    truncated = [t[:EMBEDDING_MAX_CHARS] for t in texts]

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    payload = {"model": model, "input": truncated}

    response = requests.post(f"{proxy_url}/v1/embeddings", json=payload, headers=headers)
    response.raise_for_status()

    result = response.json()
    sorted_data = sorted(result["data"], key=lambda x: x["index"])
    return [item["embedding"] for item in sorted_data]


def generate_embeddings_batched(
    texts: list[str],
    model: str = EMBEDDING_MODEL,
    batch_size: int = EMBEDDING_BATCH_SIZE,
) -> list[list[float]]:
    """Generate embeddings in batches to respect API limits."""
    all_embeddings: list[list[float]] = []

    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        logger.info("Embedding batch %d/%d (%d texts)", i // batch_size + 1,
                     (len(texts) + batch_size - 1) // batch_size, len(batch))
        embeddings = generate_embeddings(batch, model=model)
        all_embeddings.extend(embeddings)

    return all_embeddings
