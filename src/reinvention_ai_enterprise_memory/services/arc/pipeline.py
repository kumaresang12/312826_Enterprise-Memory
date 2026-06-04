"""
ARC Pipeline Orchestrator

Runs Steps 1→7 of the ARC enriched retrieval pipeline:
  Step 1:  Query optimization (LLM rewrite)
  Step 1b: Dual-query strategy (prepend original query)
  Step 2:  Vector retrieval (batch embed + parallel Milvus search)
  Step 3:  Entity identification (group chunks by source_id)
  Step 4:  LLM entity selection
  Step 5:  Companion loading + budget enforcement
  Step 6:  Build companion_summary per entity
  Step 7:  Package result
"""

import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_bm25_search import (
    MilvusBM25SearchAdapter,
)
from src.reinvention_ai_enterprise_memory.core.vectorstores.apply_mmr_to_pool import (
    MMRApplyertoPool,
)
from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import get_milvus_adapter
from src.reinvention_ai_enterprise_memory.models.arc_retrieval import (
    ArcEntity,
    PipelineMetadata,
)
from src.reinvention_ai_enterprise_memory.services.multi_query_retrieval_service import (
    MultiQueryRetrievalService,
)
from src.reinvention_ai_enterprise_memory.services.hyde_retrieval_service import retrieve_with_hyde
from src.reinvention_ai_enterprise_memory.services.arc.query_optimizer import optimize_query
from src.reinvention_ai_enterprise_memory.services.arc.entity_selector import (
    Entity,
    identify_entities,
    select_entities_llm,
    _score_based_fallback,
)
from src.reinvention_ai_enterprise_memory.services.arc.companion_loader import (
    load_companion,
    enforce_budget,
    build_companion_summary,
    COMPANION_BUDGET_TOKENS,
    _trim_assets_for_synthesis,
    _count_tokens,
)
from src.reinvention_ai_enterprise_memory.utils.retrieval_utils import (
    build_chunk_result,
    resolve_collection_name,
)

logger = logging.getLogger(__name__)


def run_arc_pipeline(
    search_query: str,
    chunk_limit: int,
    similarity_threshold: float,
    tenant_id: str,
    classification_context: str,
    language: str,
    retrieval_method: str,
    llm_model: str,
    embedding_service: LiteLLMEmbeddingService,
    collection_name: str,
    skip_query_optimization: bool = False,
    requested_sections: list[str] | None = None,
) -> dict:
    """Run the full ARC enriched retrieval pipeline.

    Args:
        search_query: User's search query.
        chunk_limit: Max chunks per sub-query from Milvus.
        similarity_threshold: Floor similarity (0.0–1.0).
        tenant_id: Tenant identifier (em_arc).
        classification_context: Classification context (arc).
        language: Language code (en).
        retrieval_method: 'hybrid', 'semantic', 'mmr', 'multi_query', or 'hyde'.
        llm_model: Model name from tenant config.
        embedding_service: LiteLLM service instance.
        collection_name: Resolved Milvus collection name.
        skip_query_optimization: If True, skip Step 1.
        requested_sections: Sections to load. None = all.

    Returns:
        Dict with keys: entities, chunks, pipeline_metadata, warnings
    """
    start_time = time.time()
    warnings: list[str] = []
    step_latencies: dict[str, float] = {}

    # ── Step 1: Query Optimization ──
    step1_start = time.time()
    optimized_query = None
    if skip_query_optimization:
        sub_queries = [search_query]
        optimization_status = "skipped"
    else:
        try:
            optimized_queries = optimize_query(search_query, embedding_service, llm_model)
            optimization_status = "optimized"
            optimized_query = optimized_queries[0] if optimized_queries else search_query

            # Step 1b: Dual-query — prepend original if not already present
            if search_query.strip() not in [q.strip() for q in optimized_queries]:
                sub_queries = [search_query] + optimized_queries
            else:
                sub_queries = optimized_queries
        except Exception:
            logger.exception("Query optimization failed")
            sub_queries = [search_query]
            optimization_status = "error_used_original"
            warnings.append("Query optimization failed, used original query")

    step1_ms = (time.time() - step1_start) * 1000
    step_latencies["step1_query_optimization"] = round(step1_ms, 1)
    logger.info(
        "ARC Step 1 complete — status=%s, sub_queries=%d, latency=%.1fms",
        optimization_status,
        len(sub_queries),
        step1_ms,
    )

    # ── Step 2: Vector Retrieval (batch embed + parallel search) ──
    step2_start = time.time()
    all_chunks, chunk_dedup = _retrieve_chunks(
        sub_queries=sub_queries,
        chunk_limit=chunk_limit,
        similarity_threshold=similarity_threshold,
        retrieval_method=retrieval_method,
        embedding_service=embedding_service,
        collection_name=collection_name,
        tenant_id=tenant_id,
        llm_model=llm_model,
    )

    step2_ms = (time.time() - step2_start) * 1000
    step_latencies["step2_vector_retrieval"] = round(step2_ms, 1)
    logger.info("ARC Step 2 complete — %d unique chunks retrieved, latency=%.1fms", len(all_chunks), step2_ms)

    if not all_chunks:
        # No chunks found — return empty result
        elapsed_ms = (time.time() - start_time) * 1000
        return _build_empty_result(
            optimization_status, optimized_query, elapsed_ms, warnings,
            total_candidates=0,
            sub_query_count=len(sub_queries),
            step_latencies=step_latencies,
        )

    # ── Step 3: Entity Identification ──
    step3_start = time.time()
    candidates = identify_entities(all_chunks)
    total_candidates = len(candidates)
    step3_ms = (time.time() - step3_start) * 1000
    step_latencies["step3_entity_identification"] = round(step3_ms, 1)
    logger.info("ARC Step 3 complete — %d candidate entities identified, latency=%.1fms", total_candidates, step3_ms)

    if not candidates:
        warnings.append("No ARC entities identified from retrieved chunks; returning chunk-only response")
        chunk_results = [build_chunk_result(chunk, score_key="score") for chunk in all_chunks]
        elapsed_ms = (time.time() - start_time) * 1000
        return {
            "entities": [],
            "chunks": chunk_results,
            "pipeline_metadata": PipelineMetadata(
                query_optimization=optimization_status,
                optimized_query=optimized_query,
                sub_query_count=len(sub_queries),
                entity_selection="skipped",
                selected_sections=requested_sections,
                total_candidates=0,
                companion_budget_chars=0,
                companion_budget_limit=COMPANION_BUDGET_TOKENS,
                latency_ms=round(elapsed_ms, 1),
                step_latencies_ms=step_latencies,
            ),
            "warnings": warnings,
        }

    # ── Step 4: LLM Entity Selection ──
    step4_start = time.time()
    try:
        selected_slugs = select_entities_llm(
            query=search_query,
            candidates=candidates,
            llm_service=embedding_service,
            llm_model=llm_model,
        )
        entity_selection_status = "llm"
    except Exception:
        logger.exception("LLM entity selection failed, using score-based fallback")
        selected_slugs = _score_based_fallback(candidates)
        entity_selection_status = "score_based_fallback"
        warnings.append("LLM entity selection failed, used score-based fallback")

    # Filter candidates to selected entities (preserve order)
    slug_to_entity = {e.slug: e for e in candidates}
    selected_entities = [slug_to_entity[s] for s in selected_slugs if s in slug_to_entity]

    if not selected_entities:
        # Fallback if none of the LLM-selected slugs matched
        selected_entities = candidates[:3]
        entity_selection_status = "score_based_fallback"
        warnings.append("No matching entities after LLM selection, used top-3 by score")

    step4_ms = (time.time() - step4_start) * 1000
    step_latencies["step4_entity_selection"] = round(step4_ms, 1)
    logger.info(
        "ARC Step 4 complete — %d entities selected (method=%s), latency=%.1fms",
        len(selected_entities),
        entity_selection_status,
        step4_ms,
    )

    # ── Step 5: Companion Loading + Budget Enforcement ──
    step5_start = time.time()
    for entity in selected_entities:
        companion = load_companion(
            slug=entity.slug,
            entity_type=entity.entity_type,
            sections=requested_sections,
        )
        if companion:
            entity.companion_data = companion
        else:
            warnings.append(f"Companion data not found for {entity.entity_type}: {entity.slug}")

    # Enforce budget
    selected_entities = enforce_budget(selected_entities)

    companion_synthesis_tokens = sum(
        _count_tokens(json.dumps(
            _trim_assets_for_synthesis(e.companion_data, e.entity_type),
            ensure_ascii=False,
        ))
        for e in selected_entities
        if e.companion_data
    )
    companion_full_chars = sum(
        len(json.dumps(e.companion_data, ensure_ascii=False))
        for e in selected_entities
        if e.companion_data
    )
    step5_ms = (time.time() - step5_start) * 1000
    step_latencies["step5_companion_loading"] = round(step5_ms, 1)
    logger.info(
        "ARC Step 5 complete — %d entities loaded, "
        "synthesis=%d tokens / %d limit, full=%d chars, latency=%.1fms",
        len([e for e in selected_entities if e.companion_data]),
        companion_synthesis_tokens,
        COMPANION_BUDGET_TOKENS,
        companion_full_chars,
        step5_ms,
    )

    # ── Step 6: Build companion_summary per entity ──
    # Uses synthesis-trimmed companion (lean assets) so the summary matches
    # what survived budget enforcement.  Full companion_data is preserved
    # on the entity for IH entity normalisation.
    step6_start = time.time()
    for entity in selected_entities:
        if entity.companion_data:
            synthesis_data = _trim_assets_for_synthesis(
                entity.companion_data, entity.entity_type
            )
            entity.companion_summary = build_companion_summary(
                entity.entity_type, synthesis_data
            )

    step6_ms = (time.time() - step6_start) * 1000
    step_latencies["step6_companion_summary"] = round(step6_ms, 1)
    logger.info("ARC Step 6 complete — companion summaries built, latency=%.1fms", step6_ms)

    # ── Step 7: Package Result ──
    step7_start = time.time()

    arc_entities = [
        ArcEntity(
            entity_type=e.entity_type,
            slug=e.slug,
            confidence=e.confidence,
            chunk_count=e.chunk_count,
            content_types=e.content_types,
            companion_data=e.companion_data,
            companion_summary=e.companion_summary,
        )
        for e in selected_entities
    ]

    # Build ChunkResult objects from raw chunk dicts
    chunk_results = [build_chunk_result(chunk, score_key="score") for chunk in all_chunks]

    step7_ms = (time.time() - step7_start) * 1000
    step_latencies["step7_package_result"] = round(step7_ms, 1)

    elapsed_ms = (time.time() - start_time) * 1000

    pipeline_metadata = PipelineMetadata(
        query_optimization=optimization_status,
        optimized_query=optimized_query,
        sub_query_count=len(sub_queries),
        entity_selection=entity_selection_status,
        selected_sections=requested_sections,
        total_candidates=total_candidates,
        companion_budget_chars=companion_synthesis_tokens,
        companion_budget_limit=COMPANION_BUDGET_TOKENS,
        latency_ms=round(elapsed_ms, 1),
        step_latencies_ms=step_latencies,
    )

    logger.info(
        "ARC Step 7 complete — packaging done, latency=%.1fms", step7_ms
    )
    logger.info(
        "ARC pipeline complete — %d entities, %d chunks, %.1fms | Step latencies: %s",
        len(arc_entities),
        len(chunk_results),
        elapsed_ms,
        ", ".join(f"{k}={v}ms" for k, v in step_latencies.items()),
    )

    return {
        "entities": arc_entities,
        "chunks": chunk_results,
        "pipeline_metadata": pipeline_metadata,
        "warnings": warnings,
    }


def _retrieve_chunks(
    sub_queries: list[str],
    chunk_limit: int,
    similarity_threshold: float,
    retrieval_method: str,
    embedding_service: LiteLLMEmbeddingService,
    collection_name: str,
    tenant_id: str,
    llm_model: str,
) -> tuple[list[dict], set[str]]:
    """Step 2: Batch embed sub-queries and run parallel Milvus searches.

    Returns:
        Tuple of (deduplicated chunk list, set of seen chunk_ids).
    """
    # Batch embed all sub-queries in one call
    try:
        embeddings = embedding_service.generate_embeddings(sub_queries)
    except Exception:
        logger.exception("Batch embedding failed for ARC sub-queries")
        return [], set()

    if len(embeddings) != len(sub_queries):
        logger.error(
            "Embedding count mismatch: got %d for %d queries",
            len(embeddings),
            len(sub_queries),
        )
        return [], set()

    def _search_single(query: str, embedding: list[float]) -> list[dict]:
        if retrieval_method == "hybrid":
            adapter = MilvusBM25SearchAdapter()
            return adapter.hybrid_search(
                collection_name=collection_name,
                query=query,
                query_embedding=embedding,
                top_k=chunk_limit,
                threshold=similarity_threshold,
            )
        elif retrieval_method == "mmr":
            milvus = get_milvus_adapter()
            pool_multiplier = 4
            pool_size = max(chunk_limit * pool_multiplier, 16)
            candidate_pool = milvus.search_similar_semantic(
                collection_name=collection_name,
                query_embedding=embedding,
                tenant_id=tenant_id,
                top_k=pool_size,
            )
            mmr_applier = MMRApplyertoPool()
            return mmr_applier.apply_mmr(
                candidate_pool=candidate_pool,
                query_embedding=embedding,
                top_k=chunk_limit,
            )
        elif retrieval_method == "hyde":
            # HyDE retrieval - generate hypothetical document and search
            results, _ = retrieve_with_hyde(
                collection_name=collection_name,
                query=query,
                query_embedding=embedding,
                tenant_id=tenant_id,
                top_k=chunk_limit,
                similarity_threshold=similarity_threshold,
                embedding_service=embedding_service,
                llm_model_name=llm_model,
                ingestion_ids=None,
                specified_version=None,
            )
            return results
        else:  # semantic or multi_query (both use semantic search)
            milvus = get_milvus_adapter()
            results = milvus.search_similar_semantic(
                collection_name=collection_name,
                query_embedding=embedding,
                tenant_id=tenant_id,
                top_k=chunk_limit,
            )
            return [
                row for row in results
                if float(row.get("score", 0.0) or 0.0) >= similarity_threshold
            ]

    # Run Milvus searches in parallel and collect results per query
    query_results: dict[int, list[dict]] = {}
    
    with ThreadPoolExecutor(max_workers=len(sub_queries)) as executor:
        futures = {
            executor.submit(_search_single, query, emb): idx
            for idx, (query, emb) in enumerate(zip(sub_queries, embeddings))
        }
        for future in as_completed(futures):
            query_idx = futures[future]
            try:
                results = future.result()
                query_results[query_idx] = results
            except Exception:
                logger.exception(
                    "Milvus search failed for query %d: %s",
                    query_idx,
                    sub_queries[query_idx][:80],
                )
                query_results[query_idx] = []

    # Apply fusion strategy based on retrieval method
    if retrieval_method == "multi_query" and len(sub_queries) > 1:
        # Use RRF fusion for multi-query retrieval
        logger.info(
            "ARC using RRF fusion for multi-query retrieval (%d queries)",
            len(sub_queries),
        )
        all_chunks = MultiQueryRetrievalService.apply_rrf_fusion(query_results)
        seen_chunk_ids = {
            chunk.get("chunk_id") or str(chunk.get("id", ""))
            for chunk in all_chunks
        }
    else:
        # Use simple deduplication for hybrid/semantic
        all_chunks: list[dict] = []
        seen_chunk_ids: set[str] = set()
        
        for idx in sorted(query_results.keys()):
            results = query_results[idx]
            for chunk in results:
                chunk_id = chunk.get("chunk_id") or str(chunk.get("id", ""))
                if chunk_id and chunk_id not in seen_chunk_ids:
                    seen_chunk_ids.add(chunk_id)
                    all_chunks.append(chunk)
        
        # Sort by score descending
        all_chunks.sort(
            key=lambda c: float(c.get("score", 0.0) or 0.0),
            reverse=True,
        )

    return all_chunks, seen_chunk_ids


def _build_empty_result(
    optimization_status: str,
    optimized_query: str | None,
    elapsed_ms: float,
    warnings: list[str],
    total_candidates: int = 0,
    sub_query_count: int = 1,
    step_latencies: dict[str, float] | None = None,
) -> dict:
    """Build an empty ARC pipeline result."""
    return {
        "entities": [],
        "chunks": [],
        "pipeline_metadata": PipelineMetadata(
            query_optimization=optimization_status,
            optimized_query=optimized_query,
            sub_query_count=sub_query_count,
            entity_selection="skipped",
            selected_sections=None,
            total_candidates=total_candidates,
            companion_budget_chars=0,
            companion_budget_limit=COMPANION_BUDGET_TOKENS,
            latency_ms=round(elapsed_ms, 1),
            step_latencies_ms=step_latencies,
        ),
        "warnings": warnings,
    }
