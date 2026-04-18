from __future__ import annotations

import hashlib
import math
import re


TOKEN_SPLIT = re.compile(r"[^a-zA-Z0-9]+")


def _tokenize(text: str) -> list[str]:
    return [t.lower() for t in TOKEN_SPLIT.split(text) if t]


def deterministic_embedding(text: str, dim: int) -> list[float]:
    """Build a deterministic dense embedding suitable for vector DB benchmarking.

    This is not an LLM embedding model but provides stable semantic-ish token hashing
    to enable real vector inserts and nearest-neighbor retrieval in Milvus.
    """
    vec = [0.0] * dim
    tokens = _tokenize(text)

    if not tokens:
        return vec

    for token in tokens:
        digest = hashlib.blake2b(token.encode("utf-8"), digest_size=16).digest()
        for i in range(0, len(digest), 2):
            idx = int.from_bytes(digest[i : i + 2], byteorder="big") % dim
            vec[idx] += 1.0

    norm = math.sqrt(sum(v * v for v in vec))
    if norm == 0:
        return vec
    return [round(v / norm, 8) for v in vec]
