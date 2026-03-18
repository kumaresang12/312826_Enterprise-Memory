import time
import redis
import hashlib
import json
from sentence_transformers import SentenceTransformer

# -----------------------------
# Setup
# -----------------------------
redis_client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)
redis_client.flushdb()  # force cache miss

MODEL_NAME = "all-MiniLM-L6-v2"
model = SentenceTransformer(MODEL_NAME)
CACHE_TTL_SECONDS = 3600

def hash_query(text: str) -> str:
    return hashlib.sha256(f"{MODEL_NAME}::{text}".encode()).hexdigest()

def generate_embedding(text: str):
    return model.encode(text, normalize_embeddings=True).tolist()

def get_embedding_miss(text: str):
    key = hash_query(text)

    start = time.perf_counter()
    embedding = generate_embedding(text)
    redis_client.setex(key, CACHE_TTL_SECONDS, json.dumps(embedding))
    latency_ms = (time.perf_counter() - start) * 1000

    return latency_ms

# -----------------------------
# Run benchmark
# -----------------------------
latencies = []

queries = [
    "What is Redis?",
    "Explain caching",
    "What is an embedding?",
    "Redis vs Memcached",
    "Why caching is useful?"
]

for q in queries:
    latency = get_embedding_miss(q)
    latencies.append(latency)
    print(f"CACHE MISS | {latency:.2f} ms")

# Save results
with open("cache_miss_latencies.txt", "w") as f:
    for l in latencies:
        f.write(f"{l}\n")
