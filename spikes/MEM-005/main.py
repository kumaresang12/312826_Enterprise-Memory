from redis_embedding_cache import get_or_create_embedding

queries = [
    "What is Redis?",
    "What is Redis?",
    "Explain caching strategies",
    "Explain caching strategies"
]

for q in queries:
    emb = get_or_create_embedding(q)
    print(f"Embedding length: {len(emb)}\n")
