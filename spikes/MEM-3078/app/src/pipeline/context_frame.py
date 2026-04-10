import asyncio
from time import perf_counter

from src.cache.redis_client import RedisCache, cache_key
from src.graph.neo4j_client import Neo4jJourneyClient
from src.metrics.instrumentation import (
    CACHE_HIT_COUNTER,
    CACHE_MISS_COUNTER,
    REQUEST_COUNTER,
    REQUEST_TOTAL_MS,
    STAGE_HISTOGRAM_MS,
    latency_store,
)
from src.models.request_response import ContextFrameRequest, ContextFrameResponse, StageLatency
from src.pipeline.stages import fetch_project_context, merge_context_frame
from src.rag.rag_client import RagClient


class ContextFrameService:
    def __init__(self) -> None:
        self.redis = RedisCache()
        self.neo4j = Neo4jJourneyClient()
        self.rag = RagClient()

    async def initialize(self) -> None:
        await self.rag.initialize()
        await self.neo4j.initialize()

    async def close(self) -> None:
        await self.redis.close()
        await self.rag.close()
        await self.neo4j.close()

    async def run(self, payload: ContextFrameRequest, scenario: str = "manual") -> ContextFrameResponse:
        request_start = perf_counter()
        REQUEST_COUNTER.labels(scenario=scenario, cache_mode=payload.cache_mode).inc()

        full_key = cache_key("context-frame", payload.tenant_id, payload.project_id, payload.user_query)
        rag_key = cache_key("rag", payload.tenant_id, payload.project_id, payload.user_query)
        journey_key = cache_key("journey", payload.tenant_id, payload.project_id, payload.user_query)

        cache_hit = False
        cache_hit_ms = None

        if payload.cache_mode == "full":
            start = perf_counter()
            cached_full = await self.redis.get_json(full_key)
            cache_hit_ms = (perf_counter() - start) * 1000.0
            if cached_full is not None:
                cache_hit = True
                CACHE_HIT_COUNTER.labels(scenario=scenario, cache_mode=payload.cache_mode).inc()
                STAGE_HISTOGRAM_MS.labels(stage="cache_hit", scenario=scenario).observe(cache_hit_ms)
                total_ms = (perf_counter() - request_start) * 1000.0
                REQUEST_TOTAL_MS.labels(scenario=scenario).observe(total_ms)
                row = {
                    "project_context_ms": 0.0,
                    "rag_ms": 0.0,
                    "neo4j_ms": 0.0,
                    "merge_ms": 0.0,
                    "cache_hit_ms": round(cache_hit_ms, 2),
                    "total_ms": round(total_ms, 2),
                    "cache_hit": True,
                }
                latency_store.add(scenario, row)
                return ContextFrameResponse(
                    scenario=scenario,
                    data=cached_full,
                    latency=StageLatency(**row),
                )
            CACHE_MISS_COUNTER.labels(scenario=scenario, cache_mode=payload.cache_mode).inc()

        project_start = perf_counter()
        project_context = await fetch_project_context(payload.tenant_id, payload.project_id)
        project_context_ms = (perf_counter() - project_start) * 1000.0
        STAGE_HISTOGRAM_MS.labels(stage="project_context", scenario=scenario).observe(project_context_ms)

        rag_result: dict | None = None
        journey_result: dict | None = None
        rag_ms = 0.0
        neo4j_ms = 0.0

        async def _run_rag() -> tuple[dict, float]:
            nonlocal cache_hit
            if payload.cache_mode == "rag":
                start = perf_counter()
                cached_rag = await self.redis.get_json(rag_key)
                cache_elapsed = (perf_counter() - start) * 1000.0
                if cached_rag is not None:
                    cache_hit = True
                    STAGE_HISTOGRAM_MS.labels(stage="cache_hit", scenario=scenario).observe(cache_elapsed)
                    return cached_rag, 0.0
            start = perf_counter()
            result = await self.rag.query(payload.tenant_id, payload.project_id, payload.user_query)
            elapsed = (perf_counter() - start) * 1000.0
            if payload.cache_mode == "rag":
                await self.redis.set_json(rag_key, result)
            return result, elapsed

        async def _run_journey() -> tuple[dict, float]:
            nonlocal cache_hit
            if payload.cache_mode == "journey":
                start = perf_counter()
                cached_journey = await self.redis.get_json(journey_key)
                cache_elapsed = (perf_counter() - start) * 1000.0
                if cached_journey is not None:
                    cache_hit = True
                    STAGE_HISTOGRAM_MS.labels(stage="cache_hit", scenario=scenario).observe(cache_elapsed)
                    return cached_journey, 0.0
            start = perf_counter()
            result = await self.neo4j.lookup_journey(payload.tenant_id, payload.project_id)
            elapsed = (perf_counter() - start) * 1000.0
            if payload.cache_mode == "journey":
                await self.redis.set_json(journey_key, result)
            return result, elapsed

        if payload.parallel:
            (rag_result, rag_ms), (journey_result, neo4j_ms) = await asyncio.gather(_run_rag(), _run_journey())
        else:
            rag_result, rag_ms = await _run_rag()
            journey_result, neo4j_ms = await _run_journey()

        STAGE_HISTOGRAM_MS.labels(stage="rag", scenario=scenario).observe(rag_ms)
        STAGE_HISTOGRAM_MS.labels(stage="neo4j", scenario=scenario).observe(neo4j_ms)

        merge_start = perf_counter()
        merged = merge_context_frame(project_context, rag_result, journey_result)
        merge_ms = (perf_counter() - merge_start) * 1000.0
        STAGE_HISTOGRAM_MS.labels(stage="merge", scenario=scenario).observe(merge_ms)

        if payload.cache_mode == "full":
            await self.redis.set_json(full_key, merged)

        total_ms = (perf_counter() - request_start) * 1000.0
        REQUEST_TOTAL_MS.labels(scenario=scenario).observe(total_ms)

        if cache_hit:
            CACHE_HIT_COUNTER.labels(scenario=scenario, cache_mode=payload.cache_mode).inc()
        else:
            CACHE_MISS_COUNTER.labels(scenario=scenario, cache_mode=payload.cache_mode).inc()

        row = {
            "project_context_ms": round(project_context_ms, 2),
            "rag_ms": round(rag_ms, 2),
            "neo4j_ms": round(neo4j_ms, 2),
            "merge_ms": round(merge_ms, 2),
            "total_ms": round(total_ms, 2),
            "cache_hit_ms": round(cache_hit_ms, 2) if cache_hit_ms is not None else None,
            "cache_hit": cache_hit,
        }
        latency_store.add(scenario, row)

        return ContextFrameResponse(
            scenario=scenario,
            data=merged,
            latency=StageLatency(**row),
        )
