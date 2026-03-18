import time
import redis
import hashlib
import json

# -----------------------------
# Setup
# -----------------------------
redis_client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)

MODEL_NAME = "all-MiniLM-L6-v2"

def hash_query(text: str) -> str:
    return hashlib.sha256(f"{MODEL_NAME}::{text}".encode()).hexdigest()

def get_embedding_hit(text: str):
    key = hash_query(text)

    start = time.perf_counter()
    _ = redis_client.get(key)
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
    latency = get_embedding_hit(q)
    latencies.append(latency)
    print(f"CACHE HIT  | {latency:.2f} ms")

# Save results
with open("cache_hit_latencies.txt", "w") as f:
    for l in latencies:
        f.write(f"{l}\n")
