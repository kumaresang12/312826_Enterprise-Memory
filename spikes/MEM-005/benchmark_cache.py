from redis_embedding_cache import get_or_create_embedding
import time

queries = [
    "What is Redis?",
    "What is Redis?",
    "Explain caching strategies",
    "Explain caching strategies",
]

print("\n--- Running Cache Benchmark ---\n")

for q in queries:
    get_or_create_embedding(q)
    time.sleep(0.5)  # optional (avoid CPU spikes)
