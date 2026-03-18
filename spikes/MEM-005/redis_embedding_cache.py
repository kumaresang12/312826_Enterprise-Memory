import redis
import json
import time
import numpy as np
import os
import torch
from typing import List
from transformers import AutoTokenizer, AutoModel

# -----------------------------
# Redis connection
# -----------------------------
REDIS_HOST = os.getenv("REDIS_HOST", "redis")
REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    db=0,
    decode_responses=True,
    socket_connect_timeout=5,
    retry_on_timeout=True
)

CACHE_TTL_SECONDS = 3600  # 1 hour

# -----------------------------
# Embedding model configuration
# Using HuggingFace transformers with mean pooling
# all-MiniLM-L6-v2 is a fast, lightweight model (22MB) with 384-dim embeddings
# Average inference time: 10-50ms per query
# -----------------------------
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDING_DIM = 384

# Load model and tokenizer once at startup
try:
    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModel.from_pretrained(MODEL_NAME)
    # Set to eval mode for inference
    model.eval()
    print(f"✅ Loaded embedding model: {MODEL_NAME}")
except Exception as e:
    print(f"❌ Failed to load model: {e}")
    tokenizer = None
    model = None


def mean_pooling(model_output, attention_mask):
    """Mean Pooling - Take attention mask into account for correct averaging"""
    token_embeddings = model_output[0]
    input_mask_expanded = attention_mask.unsqueeze(-1).expand(token_embeddings.size()).float()
    return torch.sum(token_embeddings * input_mask_expanded, 1) / torch.clamp(input_mask_expanded.sum(1), min=1e-9)


def generate_embedding(text: str) -> List[float]:
    """Generate embedding using transformers model with mean pooling"""
    if model is None or tokenizer is None:
        raise RuntimeError("Embedding model not loaded")
    
    # Tokenize input
    encoded_input = tokenizer(text, padding=True, truncation=True, return_tensors='pt')
    
    # Compute token embeddings
    with torch.no_grad():
        model_output = model(**encoded_input)
    
    # Perform mean pooling
    sentence_embeddings = mean_pooling(model_output, encoded_input['attention_mask'])
    
    # Convert to list
    embedding = sentence_embeddings[0].cpu().numpy().tolist()
    return embedding


# -----------------------------
# Cache functions
# -----------------------------# Generate cache key from text
def _get_cache_key(text: str) -> str:
    """Generate unique cache key for text"""
    import hashlib
    key = f"{MODEL_NAME}::{text}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


# Cache functions
def get_embedding_from_cache(text: str):
    cache_key = _get_cache_key(text)
    cached = redis_client.get(cache_key)

    if cached:
        return json.loads(cached)["embedding"]

    return None


def store_embedding_in_cache(text: str, embedding: List[float]):
    cache_key = _get_cache_key(text)

    payload = {
        "text": text,
        "embedding": embedding,
        "model": MODEL_NAME,
        "created_at": time.time()
    }

    redis_client.setex(
        cache_key,
        CACHE_TTL_SECONDS,
        json.dumps(payload)
    )


def invalidate_cache_entry(text: str):
    """Invalidate a specific cache entry"""
    cache_key = _get_cache_key(text)
    redis_client.delete(cache_key)
    return True


def invalidate_all_cache():
    """Clear all cache entries"""
    redis_client.flushdb()
    return True


def get_cache_info():
    """Get cache statistics"""
    info = redis_client.info()
    return {
        "used_memory": info.get("used_memory", 0),
        "used_memory_human": info.get("used_memory_human", "0B"),
        "db_keys": redis_client.dbsize()
    }


def get_cache_entry(text: str):
    """Get cached entry with metadata"""
    cache_key = _get_cache_key(text)
    cached = redis_client.get(cache_key)
    if cached:
        return json.loads(cached)
    return None


def get_or_create_embedding(text: str):
    start = time.perf_counter()

    # 1️⃣ Try cache
    embedding = get_embedding_from_cache(text)
    if embedding is not None:
        latency_ms = (time.perf_counter() - start) * 1000
        print(f"✅ CACHE HIT  | {latency_ms:.2f} ms")
        return embedding

    # 2️⃣ Cache miss → model inference
    embedding = generate_embedding(text)
    store_embedding_in_cache(text, embedding)

    latency_ms = (time.perf_counter() - start) * 1000
    print(f"❌ CACHE MISS | {latency_ms:.2f} ms")
    return embedding
