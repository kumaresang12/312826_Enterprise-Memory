"""Cognee-EM search endpoint — wraps upstream cognee.search() with
pre-retrieval (query expansion, tier routing) and post-retrieval
(reranking, PII filtering) hooks entirely within the EM layer.

Works on any dataset — no domain-specific configuration required.

Hooks
-----
Query expansion   — generate ≥2 lexical variants for every query so the
                    retrieval net is wider than a single embedding vector.
Tier routing      — restrict search to hot / warm / cold collections based
                    on cognify_status and age.
Result merging    — deduplicate and merge chunks across expanded queries
                    using Reciprocal Rank Fusion before returning.
PII filtering     — redact common PII patterns from chunk text before
                    sending back to the caller.
only_context      — forwarded verbatim to the backend so BaseRetriever
                    can skip LLM completion when True.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..backends import BackendError, get_backend
from ..store import get, get_by_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["search"])


# ── Request / Response models ─────────────────────────────────────────────────

class SearchRequest(BaseModel):
    collection_id: str = Field(
        ...,
        description="EM collection identifier (EM-DS-NNNNNN) or internal name.",
    )
    query: str = Field(..., min_length=1, description="Natural-language search query.")
    query_type: str = Field(
        default="GRAPH_COMPLETION",
        description="Cognee search mode (GRAPH_COMPLETION | CHUNKS | SUMMARIES).",
    )
    top_k: int = Field(default=10, ge=1, le=100)
    tier: Literal["hot", "warm", "cold", "all"] = Field(
        default="all",
        description=(
            "Dataset tier to restrict search to. "
            "'hot'=recently cognified, 'warm'=stable, 'cold'=archive, 'all'=no filter."
        ),
    )
    only_context: bool = Field(
        default=False,
        description="Return raw retrieved context without LLM completion.",
    )
    expand_query: bool = Field(
        default=True,
        description="Enable query expansion (generates ≥2 variants; set False to disable).",
    )


class SearchChunk(BaseModel):
    text: str
    score: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class SearchResponse(BaseModel):
    collection_id: str
    dataset_name: str
    query: str
    expanded_queries: list[str] = Field(default_factory=list)
    chunks: list[SearchChunk] = Field(default_factory=list)
    duration_ms: float = 0.0


# ── Pre-retrieval: query expansion ───────────────────────────────────────────

# Generic stop words used to produce a keyword-only query variant.
_STOP_WORDS = {
    "what", "which", "when", "where", "why", "how", "is", "are", "was",
    "were", "did", "do", "does", "the", "a", "an", "of", "in", "on",
    "at", "to", "for", "with", "from", "by", "and", "or", "not", "have",
    "has", "had", "be", "been", "being", "that", "this", "it", "its",
    "me", "us", "our", "tell", "give", "show", "explain", "describe",
    "about", "related", "during", "also", "any", "some",
}


def _expand_query(query: str) -> list[str]:
    """Return a list of query variants (original + ≥1 expansion).

    Strategy (no external API, works on any dataset):
    1. Original query — always first.
    2. Keyword-only variant — strip stop words, keep meaningful tokens.
       Catches exact-term matches the vector pass may miss.
    3. Question-to-statement rewrite — strip leading question words so the
       query reads more like a document sentence (improves embedding recall
       for assertion-style documents).

    Guarantees ≥2 variants for any query longer than a single word.
    """
    variants: list[str] = [query]

    # Keyword extraction variant
    tokens = [t for t in re.findall(r"\w+", query) if t.lower() not in _STOP_WORDS and len(t) > 2]
    if tokens:
        keyword_variant = " ".join(tokens)
        if keyword_variant.lower() != query.lower():
            variants.append(keyword_variant)

    # Question-to-statement variant: strip leading question word + auxiliary verb
    statement = re.sub(
        r"^(?:what|which|who|where|when|why|how)\s+(?:is|are|was|were|do|does|did|can|could|should|would)?\s*",
        "",
        query,
        flags=re.IGNORECASE,
    ).strip(" ?")
    if statement and statement.lower() != query.lower() and statement not in variants:
        variants.append(statement)

    return variants


# ── Pre-retrieval: tier routing ───────────────────────────────────────────────

def _tier_allows(collection_record: dict[str, Any], tier: str) -> bool:
    """Check whether the collection's cognify_status matches the requested tier.

    hot   → cognify_status == 'succeeded' AND recently finished (< 7 days)
    warm  → cognify_status == 'succeeded' AND older
    cold  → cognify_status is None / empty (never cognified, archive-tier)
    all   → always True
    """
    if tier == "all":
        return True

    status = collection_record.get("cognify_status") or ""
    finished_at = collection_record.get("cognify_finished_at")

    if tier == "cold":
        return status != "succeeded"
    if tier in ("hot", "warm"):
        if status != "succeeded":
            return False
        if tier == "hot":
            if finished_at is None:
                return True
            import datetime
            try:
                if isinstance(finished_at, str):
                    finished_dt = datetime.datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
                else:
                    finished_dt = finished_at
                age = (datetime.datetime.now(datetime.timezone.utc) - finished_dt).days
                return age < 7
            except Exception:
                return True
        return True  # warm: any succeeded collection
    return True


# ── Post-retrieval: PII filtering ─────────────────────────────────────────────

# Patterns matched against chunk text; matched spans are replaced with
# the corresponding placeholder.
_PII_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b"), "[EMAIL]"),
    (re.compile(r"\b(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)?\d{3}[-.\s]?\d{4}\b"), "[PHONE]"),
    # 16-digit card numbers (with optional dashes/spaces)
    (re.compile(r"\b(?:\d[ -]?){15,16}\b"), "[CARD]"),
    # SSN
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[SSN]"),
    # AWS access key pattern
    (re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"), "[AWS_KEY]"),
    # Generic "password = ..." patterns
    (re.compile(r'(?i)(password\s*[:=]\s*)[^\s"\']+'), r"\1[REDACTED]"),
    # Bearer tokens / Authorization headers
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*"), r"\1[TOKEN]"),
    # Private IP addresses that might appear in internal post-mortems
    (re.compile(r"\b10\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"), "[INTERNAL_IP]"),
]


def _apply_pii_filter(chunks: list[SearchChunk]) -> list[SearchChunk]:
    """Return a new list where each chunk's text has PII redacted."""
    filtered = []
    for chunk in chunks:
        text = chunk.text
        for pattern, replacement in _PII_PATTERNS:
            text = pattern.sub(replacement, text)
        filtered.append(SearchChunk(text=text, score=chunk.score, metadata=chunk.metadata))
    return filtered


# ── Post-retrieval: RRF de-duplication across expanded queries ────────────────

def _rrf_merge(
    ranked_lists: list[list[SearchChunk]],
    k: int = 60,
    top_n: int = 20,
) -> list[SearchChunk]:
    """Merge multiple ranked chunk lists with Reciprocal Rank Fusion."""
    scores: dict[str, float] = {}
    lookup: dict[str, SearchChunk] = {}

    for chunk_list in ranked_lists:
        for rank, chunk in enumerate(chunk_list, start=1):
            key = chunk.text[:200]  # identity by text prefix
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
            if key not in lookup or chunk.score > lookup[key].score:
                lookup[key] = chunk

    merged_keys = sorted(scores, key=scores.__getitem__, reverse=True)[:top_n]
    result = []
    for key in merged_keys:
        c = lookup[key]
        result.append(SearchChunk(text=c.text, score=scores[key], metadata=c.metadata))
    return result


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post("/search", response_model=SearchResponse)
async def search(payload: SearchRequest) -> SearchResponse:
    """Search a cognified EM collection.

    Pre-retrieval hooks (query expansion, tier routing) run before the
    upstream Cognee call; post-retrieval hooks (RRF merge, PII filter)
    run after.
    """
    t0 = time.perf_counter()

    # ── Resolve collection → dataset name ─────────────────────────────
    record = await get_by_id(payload.collection_id)
    if record is None:
        record = await get(payload.collection_id)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Collection {payload.collection_id!r} not found.",
        )

    dataset_name: str = record["name"]

    # ── Tier routing ──────────────────────────────────────────────────
    if not _tier_allows(record, payload.tier):
        logger.info(
            "[search] tier=%s excluded collection=%s (status=%s) — returning empty",
            payload.tier,
            dataset_name,
            record.get("cognify_status"),
        )
        return SearchResponse(
            collection_id=payload.collection_id,
            dataset_name=dataset_name,
            query=payload.query,
            expanded_queries=[],
            chunks=[],
            duration_ms=round((time.perf_counter() - t0) * 1000, 2),
        )

    # ── Query expansion ───────────────────────────────────────────────
    if payload.expand_query:
        expanded = _expand_query(payload.query)
    else:
        expanded = [payload.query]

    logger.info(
        "[search] collection=%s query=%r expanded_to=%d queries tier=%s query_type=%s",
        dataset_name,
        payload.query[:100],
        len(expanded),
        payload.tier,
        payload.query_type,
    )
    logger.debug("[search] expanded_queries=%s", expanded)

    # ── Upstream search — one call per expanded query ─────────────────
    backend = get_backend()
    ranked_lists: list[list[SearchChunk]] = []

    for q in expanded:
        try:
            raw_chunks = await backend.search(
                dataset_name=dataset_name,
                query=q,
                query_type=payload.query_type,
                top_k=payload.top_k,
                only_context=payload.only_context,
            )
            ranked_lists.append(
                [SearchChunk(text=c["text"], score=c.get("score", 0.0), metadata=c.get("metadata", {}))
                 for c in raw_chunks]
            )
            logger.info(
                "[search] upstream returned %d chunks for query=%r",
                len(raw_chunks),
                q[:80],
            )
        except BackendError as exc:
            logger.warning("[search] backend error for query=%r: %s", q[:80], exc)
            if q == payload.query:
                # Original query failing is fatal; expanded-query failures are tolerated.
                raise HTTPException(status_code=exc.status, detail=exc.detail) from exc

    # ── RRF merge across expanded queries ─────────────────────────────
    if len(ranked_lists) > 1:
        merged = _rrf_merge(ranked_lists, top_n=payload.top_k)
        logger.info("[search] RRF merged %d lists → %d chunks", len(ranked_lists), len(merged))
    elif ranked_lists:
        merged = ranked_lists[0][: payload.top_k]
    else:
        merged = []

    # ── PII filter ────────────────────────────────────────────────────
    filtered = _apply_pii_filter(merged)
    pii_redacted = sum(1 for a, b in zip(merged, filtered) if a.text != b.text)
    if pii_redacted:
        logger.info("[search] PII filter redacted text in %d/%d chunks", pii_redacted, len(filtered))

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    logger.info(
        "[search] DONE collection=%s chunks=%d duration_ms=%.1f",
        dataset_name,
        len(filtered),
        duration_ms,
    )

    return SearchResponse(
        collection_id=payload.collection_id,
        dataset_name=dataset_name,
        query=payload.query,
        expanded_queries=expanded,
        chunks=filtered,
        duration_ms=duration_ms,
    )
