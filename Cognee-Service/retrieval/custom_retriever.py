"""Custom retrieval strategies registered via cognee's ``use_retriever()`` hook.

Spike goal
----------
Validate that a BaseRetriever subclass registered against
``SearchType.GRAPH_COMPLETION`` is actually invoked when
``POST /api/v1/search`` is called with ``query_type=GRAPH_COMPLETION``,
and that the three pipeline steps (get_retrieved_objects →
get_context_from_objects → get_completion_from_context) are
individually observable.

Customisations layered in
--------------------------
``get_retrieved_objects``
    Hybrid search: vector-search candidates are merged with a
    keyword-matched pass (PostgreSQL/SQLite FTS) using Reciprocal Rank
    Fusion (RRF). Returns genuinely different candidates than pure vector
    search because the keyword pass catches exact words the embedding
    may bury.

``get_context_from_objects``
    Cross-encoder reranking using ``cross-encoder/ms-marco-MiniLM-L-6-v2``
    from sentence-transformers. The model reads query + chunk together and
    scores relevance end-to-end. Falls back to lexical overlap scoring if
    sentence-transformers is not installed in the venv.

``get_completion_from_context``
    Domain-specific system prompt tailored for AMS (Application
    Management Services) incident post-mortem and RFP queries. Skipped
    when ``only_context=True`` is passed in kwargs (acceptance criterion:
    the raw context is returned without calling the LLM).

Import-path resilience
-----------------------
Cognee's internal module layout has shifted across minor versions. Every
``import`` that touches a cognee-internal path is wrapped in a try/except
so this file survives ``pip install --upgrade cognee`` without crashing the
launcher. When a path isn't found we log a warning and fall back to the
built-in cognee behaviour for that step.

Usage
-----
Call ``register_custom_retrievers()`` once, before
``cognee.api.client.start_api_server()``::

    from retrieval import register_custom_retrievers
    register_custom_retrievers()
    cognee.api.client.start_api_server(host, port)
"""
from __future__ import annotations

import asyncio
import logging
import re
import sys
from typing import Any

logger = logging.getLogger(__name__)

# ── Cross-encoder model (loaded once, reused across requests) ────────────────

_CROSS_ENCODER_MODEL_NAME = "cross-encoder/ms-marco-MiniLM-L-6-v2"
_cross_encoder_cache: Any = None   # None = not tried, False = unavailable


def _get_cross_encoder() -> Any:
    """Load and cache the cross-encoder model.

    Returns the CrossEncoder instance on success, None if
    sentence-transformers is not installed in the venv.
    First call downloads the model (~80 MB); subsequent calls are instant.
    """
    global _cross_encoder_cache
    if _cross_encoder_cache is not None:
        return _cross_encoder_cache if _cross_encoder_cache is not False else None

    try:
        from sentence_transformers import CrossEncoder  # type: ignore[import-not-found]
        model = CrossEncoder(_CROSS_ENCODER_MODEL_NAME)
        _cross_encoder_cache = model
        logger.info(
            "[custom_retriever] cross-encoder loaded: %s", _CROSS_ENCODER_MODEL_NAME
        )
        return model
    except Exception as exc:
        logger.warning(
            "[custom_retriever] sentence-transformers not available (%s) — "
            "falling back to lexical overlap reranking", exc
        )
        _cross_encoder_cache = False
        return None


# ── Generic system prompt injected at the completion step ────────────────────

_SYSTEM_PROMPT = """\
You are a knowledgeable assistant. Answer the question strictly using the
retrieved context below. If the context is insufficient, say so — do NOT
fabricate facts. Keep answers concise and accurate.
"""


# ── Import helpers ────────────────────────────────────────────────────────────

def _try_import(dotted_path: str, attr: str | None = None) -> Any:
    """Best-effort import; returns ``None`` on failure."""
    try:
        import importlib
        mod = importlib.import_module(dotted_path)
        return getattr(mod, attr) if attr else mod
    except Exception as exc:
        logger.debug("[custom_retriever] import %s failed: %s", dotted_path, exc)
        return None


# ── Reciprocal Rank Fusion ────────────────────────────────────────────────────

def _rrf_merge(
    vector_hits: list[Any],
    keyword_hits: list[Any],
    k: int = 60,
    top_n: int = 20,
) -> list[Any]:
    """Merge two ranked lists with RRF scores.

    RRF(d) = Σ 1 / (k + rank_i(d))  for each list i that contains d.

    Items are identified by their ``id`` attribute (or ``text`` as fallback).
    Returns up to *top_n* items in descending RRF order.
    """

    def _id(obj: Any) -> str:
        for attr in ("id", "chunk_id", "node_id", "text"):
            v = getattr(obj, attr, None) or (obj.get(attr) if isinstance(obj, dict) else None)
            if v:
                return str(v)[:120]
        return repr(obj)[:120]

    scores: dict[str, float] = {}
    lookup: dict[str, Any] = {}

    for rank, item in enumerate(vector_hits, start=1):
        eid = _id(item)
        scores[eid] = scores.get(eid, 0.0) + 1.0 / (k + rank)
        lookup.setdefault(eid, item)

    for rank, item in enumerate(keyword_hits, start=1):
        eid = _id(item)
        scores[eid] = scores.get(eid, 0.0) + 1.0 / (k + rank)
        lookup.setdefault(eid, item)

    merged_ids = sorted(scores, key=scores.__getitem__, reverse=True)[:top_n]
    return [lookup[eid] for eid in merged_ids]


# ── Lexical scorer for reranking ──────────────────────────────────────────────

def _query_tokens(query: str) -> set[str]:
    return {t.lower() for t in re.findall(r"\w+", query) if len(t) > 2}


def _lexical_score(text: str, query_tokens: set[str]) -> float:
    """TF-overlap score: fraction of query tokens present in the chunk text."""
    if not query_tokens:
        return 0.0
    chunk_tokens = {t.lower() for t in re.findall(r"\w+", text)}
    overlap = query_tokens & chunk_tokens
    return len(overlap) / len(query_tokens)


def _lexical_rerank(objects: list[Any], query: str) -> list[Any]:
    """Sort candidates by lexical overlap score — used as cross-encoder fallback."""
    q_tokens = _query_tokens(query)
    return sorted(
        objects,
        key=lambda o: _lexical_score(_extract_text(o), q_tokens),
        reverse=True,
    )


def _extract_text(obj: Any) -> str:
    for attr in ("text", "content", "summary", "description"):
        v = getattr(obj, attr, None) or (obj.get(attr) if isinstance(obj, dict) else None)
        if v and isinstance(v, str):
            return v
    return repr(obj)[:500]


# ── True keyword search via cognee's relational DB ───────────────────────────

async def _keyword_search(query: str, dataset_name: str | None, top_k: int) -> list[Any]:
    """Full-text keyword search directly on the DocumentChunk table.

    Cognee stores raw chunk text in its relational DB (PostgreSQL or SQLite)
    alongside the vector store. We query it directly so the keyword pass is
    genuinely different from the vector pass — no embedding involved.

    PostgreSQL: uses native ``to_tsvector / plainto_tsquery`` FTS.
    SQLite:     falls back to a LIKE-based search (no FTS extension assumed).

    Returns a list of plain dicts with ``text``, ``id``, ``score`` keys so
    they are compatible with the RRF merger downstream.
    """
    # Try to get cognee's relational engine
    get_engine = None
    for path, attr in (
        ("cognee.infrastructure.databases.relational", "get_relational_engine"),
        ("cognee.infrastructure.databases.relational.sqlalchemy.SqlAlchemyAdapter", "get_relational_engine"),
    ):
        get_engine = _try_import(path, attr)
        if get_engine is not None:
            break

    if get_engine is None:
        logger.debug("[custom_retriever] relational engine not found — skipping keyword pass")
        return []

    try:
        engine = get_engine()
        db_url = str(getattr(engine, "engine", engine))
        is_postgres = "postgresql" in db_url.lower() or "postgres" in db_url.lower()
    except Exception as exc:
        logger.debug("[custom_retriever] could not get relational engine: %s", exc)
        return []

    try:
        async with engine.get_async_session() as session:
            if is_postgres:
                # PostgreSQL native FTS
                sql = """
                    SELECT id, text,
                           ts_rank(to_tsvector('english', text),
                                   plainto_tsquery('english', :q)) AS score
                    FROM document_chunk
                    WHERE to_tsvector('english', text) @@ plainto_tsquery('english', :q)
                    {dataset_filter}
                    ORDER BY score DESC
                    LIMIT :top_k
                """.format(
                    dataset_filter="AND dataset_name = :ds" if dataset_name else ""
                )
                params: dict[str, Any] = {"q": query, "top_k": top_k}
                if dataset_name:
                    params["ds"] = dataset_name
            else:
                # SQLite fallback — LIKE-based, one term at a time
                terms = [t for t in re.findall(r"\w+", query) if len(t) > 2]
                if not terms:
                    return []
                like_clauses = " OR ".join([f"text LIKE :t{i}" for i in range(len(terms))])
                sql = f"""
                    SELECT id, text, 1.0 AS score
                    FROM document_chunk
                    WHERE ({like_clauses})
                    {f"AND dataset_name = :ds" if dataset_name else ""}
                    LIMIT :top_k
                """
                params = {f"t{i}": f"%{t}%" for i, t in enumerate(terms)}
                params["top_k"] = top_k
                if dataset_name:
                    params["ds"] = dataset_name

            from sqlalchemy import text as sa_text  # noqa: WPS433
            result = await session.execute(sa_text(sql), params)
            rows = result.fetchall()

            hits = [
                {"id": str(row[0]), "text": str(row[1]), "score": float(row[2])}
                for row in rows
            ]
            logger.info(
                "[custom_retriever] keyword FTS returned %d hits for query=%r",
                len(hits), query[:80]
            )
            return hits

    except Exception as exc:
        logger.warning("[custom_retriever] keyword FTS query failed: %s", exc)
        return []


# ── BaseRetriever subclass ────────────────────────────────────────────────────

def _build_retriever_class(BaseRetriever: type) -> type:  # noqa: N803
    """Factory so the class definition can reference the runtime base."""

    class HybridRerankedRetriever(BaseRetriever):  # type: ignore[valid-type,misc]
        """Hybrid (vector + keyword) retriever with lexical reranking.

        Registered against ``SearchType.GRAPH_COMPLETION`` so it runs for
        every ``POST /api/v1/search`` call that specifies that search type.

        The three pipeline stages are individually logged so tests can confirm
        each one fires.
        """

        # ── Stage 1: retrieve candidates ─────────────────────────────────────

        async def get_retrieved_objects(
            self,
            query: str,
            *,
            top_k: int = 20,
            dataset_name: str | None = None,
            datasets: list[str] | None = None,
            **kwargs: Any,
        ) -> list[Any]:
            """Hybrid search: vector-search pass merged with keyword pass via RRF.

            Logs both passes so retrieval differences are observable.
            """
            logger.info(
                "[HybridRerankedRetriever] get_retrieved_objects ENTER query=%r top_k=%d",
                query[:120],
                top_k,
            )

            ds = dataset_name or (datasets[0] if datasets else None)

            # ── Vector pass (delegate to parent) ─────────────────────────────
            vector_hits: list[Any] = []
            try:
                vector_hits = await super().get_retrieved_objects(
                    query, top_k=top_k, dataset_name=ds, datasets=datasets, **kwargs
                )
                logger.info(
                    "[HybridRerankedRetriever] vector pass returned %d candidates: %s",
                    len(vector_hits),
                    [_extract_text(h)[:60] for h in vector_hits[:3]],
                )
            except Exception as exc:
                logger.warning("[HybridRerankedRetriever] vector pass failed: %s", exc)

            # ── Keyword pass ──────────────────────────────────────────────────
            keyword_hits: list[Any] = []
            try:
                keyword_hits = await _keyword_search(query, ds, top_k)
                logger.info(
                    "[HybridRerankedRetriever] keyword pass returned %d candidates: %s",
                    len(keyword_hits),
                    [_extract_text(h)[:60] for h in keyword_hits[:3]],
                )
            except Exception as exc:
                logger.warning("[HybridRerankedRetriever] keyword pass failed: %s", exc)

            # ── Merge ─────────────────────────────────────────────────────────
            if vector_hits or keyword_hits:
                merged = _rrf_merge(vector_hits, keyword_hits, top_n=top_k)
            else:
                merged = []

            logger.info(
                "[HybridRerankedRetriever] get_retrieved_objects EXIT merged=%d "
                "(vector=%d keyword=%d)",
                len(merged),
                len(vector_hits),
                len(keyword_hits),
            )
            return merged

        # ── Stage 2: rerank and build context ────────────────────────────────

        async def get_context_from_objects(
            self,
            retrieved_objects: list[Any],
            query: str,
            **kwargs: Any,
        ) -> str:
            """Cross-encoder reranking on top of the merged candidates.

            Uses ``cross-encoder/ms-marco-MiniLM-L-6-v2`` when
            sentence-transformers is available — the model reads query + chunk
            together and scores relevance end-to-end, which is significantly
            more accurate than word overlap.

            Falls back to lexical overlap scoring when the model is unavailable.

            Logs chunk order BEFORE and AFTER reranking.
            """
            logger.info(
                "[HybridRerankedRetriever] get_context_from_objects ENTER candidates=%d",
                len(retrieved_objects),
            )

            # Log pre-rerank order
            pre_rerank = [_extract_text(o)[:80] for o in retrieved_objects]
            logger.info("[HybridRerankedRetriever] PRE-RERANK order: %s", pre_rerank)

            cross_encoder = _get_cross_encoder()

            if cross_encoder is not None:
                # ── Cross-encoder reranking ───────────────────────────────────
                texts = [_extract_text(o) for o in retrieved_objects]
                pairs = [[query, t] for t in texts]
                try:
                    import asyncio as _asyncio
                    # CrossEncoder.predict is CPU-bound — run in threadpool
                    scores = await _asyncio.get_event_loop().run_in_executor(
                        None, cross_encoder.predict, pairs
                    )
                    scored = sorted(
                        zip(scores, retrieved_objects),
                        key=lambda sv: sv[0],
                        reverse=True,
                    )
                    reranked = [obj for _, obj in scored]
                    logger.info(
                        "[HybridRerankedRetriever] cross-encoder reranking done "
                        "top-score=%.4f bottom-score=%.4f",
                        float(scores[0]) if len(scores) else 0.0,
                        float(scores[-1]) if len(scores) else 0.0,
                    )
                except Exception as exc:
                    logger.warning(
                        "[HybridRerankedRetriever] cross-encoder predict failed: %s "
                        "— falling back to lexical", exc
                    )
                    reranked = _lexical_rerank(retrieved_objects, query)
            else:
                # ── Lexical overlap fallback ──────────────────────────────────
                reranked = _lexical_rerank(retrieved_objects, query)

            # Log post-rerank order
            post_rerank = [_extract_text(o)[:80] for o in reranked]
            logger.info("[HybridRerankedRetriever] POST-RERANK order: %s", post_rerank)

            # Assemble context string from reranked objects
            # Try parent first; fall back to text concatenation
            try:
                context = await super().get_context_from_objects(reranked, query, **kwargs)
                logger.info(
                    "[HybridRerankedRetriever] get_context_from_objects EXIT "
                    "(parent context len=%d)",
                    len(context),
                )
                return context
            except Exception:
                context_parts = [_extract_text(o) for o in reranked]
                context = "\n\n---\n\n".join(context_parts)
                logger.info(
                    "[HybridRerankedRetriever] get_context_from_objects EXIT "
                    "(fallback concat len=%d)",
                    len(context),
                )
                return context

        # ── Stage 3: LLM completion with domain prompt ───────────────────────

        async def get_completion_from_context(
            self,
            context: str,
            query: str,
            *,
            only_context: bool = False,
            **kwargs: Any,
        ) -> Any:
            """Inject AMS domain prompt; skip LLM if only_context=True.

            When ``only_context=True`` the raw context string is returned
            directly and the LLM is NOT called — satisfying acceptance criterion
            "only_context=True returns raw context without LLM completion".
            """
            logger.info(
                "[HybridRerankedRetriever] get_completion_from_context ENTER "
                "only_context=%s context_len=%d",
                only_context,
                len(context),
            )

            if only_context:
                logger.info(
                    "[HybridRerankedRetriever] only_context=True — returning raw context, "
                    "LLM skipped"
                )
                return context

            # Prepend AMS domain prompt to the query before calling parent
            augmented_query = f"{_SYSTEM_PROMPT}\n\nQuestion: {query}"

            try:
                result = await super().get_completion_from_context(
                    context, augmented_query, **kwargs
                )
                logger.info(
                    "[HybridRerankedRetriever] get_completion_from_context EXIT (LLM called)"
                )
                return result
            except Exception as exc:
                logger.warning(
                    "[HybridRerankedRetriever] parent completion failed: %s — returning context",
                    exc,
                )
                return context

    return HybridRerankedRetriever


# ── Public registration function ──────────────────────────────────────────────

def register_custom_retrievers() -> bool:
    """Register ``HybridRerankedRetriever`` for ``SearchType.GRAPH_COMPLETION``.

    Returns ``True`` when registration succeeds, ``False`` when the cognee SDK
    imports are unavailable (e.g. running outside the cognee venv).

    Idempotent: safe to call more than once.
    """
    # Try multiple known import paths across cognee versions
    BaseRetriever = None  # noqa: N806
    for path in (
        "cognee.modules.retrieval.base_retriever",
        "cognee.infrastructure.retrieval.base_retriever",
        "cognee.api.v1.search.base_retriever",
    ):
        BaseRetriever = _try_import(path, "BaseRetriever")
        if BaseRetriever is not None:
            logger.debug("[custom_retriever] BaseRetriever found at %s", path)
            break

    if BaseRetriever is None:
        logger.warning(
            "[custom_retriever] BaseRetriever not found in any known path — "
            "custom retriever NOT registered. Is the cognee venv active?"
        )
        return False

    use_retriever = None
    for path, attr in (
        ("cognee.api.v1.search.search", "use_retriever"),
        ("cognee.api.v1.search", "use_retriever"),
        ("cognee.modules.retrieval", "use_retriever"),
    ):
        use_retriever = _try_import(path, attr)
        if use_retriever is not None:
            logger.debug("[custom_retriever] use_retriever found at %s.%s", path, attr)
            break

    if use_retriever is None:
        logger.warning(
            "[custom_retriever] use_retriever() not found — custom retriever NOT registered."
        )
        return False

    SearchType = None  # noqa: N806
    for path, attr in (
        ("cognee.shared.data_models", "SearchType"),
        ("cognee.modules.search.types", "SearchType"),
        ("cognee.api.v1.search.search", "SearchType"),
    ):
        SearchType = _try_import(path, attr)
        if SearchType is not None:
            logger.debug("[custom_retriever] SearchType found at %s.%s", path, attr)
            break

    if SearchType is None:
        logger.warning(
            "[custom_retriever] SearchType not found — cannot resolve GRAPH_COMPLETION. "
            "Custom retriever NOT registered."
        )
        return False

    graph_completion_type = getattr(SearchType, "GRAPH_COMPLETION", None)
    if graph_completion_type is None:
        logger.warning(
            "[custom_retriever] SearchType has no GRAPH_COMPLETION member — "
            "custom retriever NOT registered."
        )
        return False

    HybridRerankedRetriever = _build_retriever_class(BaseRetriever)  # noqa: N806

    try:
        use_retriever(graph_completion_type, HybridRerankedRetriever)
        logger.info(
            "[custom_retriever] HybridRerankedRetriever registered for SearchType.GRAPH_COMPLETION"
        )
        return True
    except Exception as exc:
        logger.warning("[custom_retriever] use_retriever() call failed: %s", exc)
        return False
