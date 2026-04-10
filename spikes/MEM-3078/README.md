# MEM-3078 Spike: Context Frame Retrieval Latency

## Objective
Measure end-to-end latency of assembling and retrieving a Context Frame and validate whether p95 and p99 can satisfy a 500ms budget.

## What is implemented
- Stage-wise latency instrumentation:
  - project_context_ms
  - rag_ms
  - neo4j_ms
  - merge_ms
  - total_ms
  - cache_hit_ms
- Percentile analysis: p50, p95, p99
- Cache scenarios:
  - none (cold)
  - full (full context frame)
  - rag (partial cache)
  - journey (partial cache)
- Parallel experiment mode for RAG + Neo4j
- Load scenarios with configurable request count and concurrency
- Monitoring stack:
  - Prometheus metrics scraping
  - Grafana dashboard provisioning

## Architecture
- benchmark-app (FastAPI): executes context frame pipeline and records timings
- milvus (vector database): stores RAG corpus embeddings and performs nearest-neighbor retrieval
- redis: cache layer for full or partial caching experiments
- neo4j: journey-history graph backend with real traversal query
- prometheus: metric collection and latency alerting
- grafana: visualization for p50/p95/p99 and cache effectiveness

Request flow:
1. Project context fetch
2. RAG query against Milvus similarity search
3. Journey history lookup (Neo4j)
4. Merge context frame
5. Optional Redis retrieval (warm paths)

## Flow Diagram
```mermaid
flowchart TD
    A[Client Request: tenant_id + project_id + user_query + cache_mode + parallel] --> B{cache_mode == full?}
    B -- Yes --> C[Redis GET full context-frame key]
    C --> D{Cache Hit?}
    D -- Yes --> E[Return cached frame]
    D -- No --> F[Continue miss path]
    B -- No --> F

    F --> G[Project Context Fetch]
    G --> H{parallel == true?}

   H -- No --> I[RAG Query in Milvus]
    I --> J[Neo4j Journey Lookup]

   H -- Yes --> K[RAG Query in Milvus async task]
    H -- Yes --> L[Neo4j Lookup in async task]
    K --> M[Join async results]
    L --> M
    J --> N[Merge Context Frame]
    M --> N

    N --> O{cache_mode}
    O -- full --> P[Redis SET full context-frame]
    O -- rag --> Q[Redis SET RAG payload]
    O -- journey --> R[Redis SET journey payload]
    O -- none --> S[No cache write]

    P --> T[Emit Prometheus stage + total metrics]
    Q --> T
    R --> T
    S --> T
    T --> U[Store sample in in-memory latency store]
    U --> V[Return response]

    E --> T2[Emit cache-hit metrics + total]
    T2 --> U2[Store sample]
    U2 --> V
```

## Scenario Definitions
1. cold
   - cache_mode: none
   - Behavior: full pipeline executed for every request.
   - Purpose: baseline latency and bottleneck discovery.
2. warm_full
   - cache_mode: full
   - Behavior: attempts full Context Frame Redis read; on hit returns immediately, on miss computes and writes cache.
   - Purpose: measure end-to-end gain from full-frame caching.
3. partial_rag
   - cache_mode: rag
   - Behavior: caches only RAG output, still executes project context + Neo4j + merge.
   - Purpose: isolate value of caching retrieval output while keeping graph stage live.
4. parallel_full
   - cache_mode: full and parallel: true
   - Behavior: in this run, effectively served fully from cache (100% hit), so parallel compute path was not exercised.
   - Purpose: validate cache-path latency under higher concurrency and verify low retrieval overhead.

## Terminology (Short Technical Glossary)
1. total_ms
   - End-to-end request processing latency observed by the app.
2. project_context_ms
   - Time spent fetching project-level static or semi-static planning context.
3. rag_ms
   - Time spent executing retrieval-augmented generation query logic backed by Milvus nearest-neighbor search.
4. neo4j_ms
   - Time spent in real graph traversal/query for journey history extraction.
5. merge_ms
   - Time spent assembling final Context Frame payload from stage outputs.
6. cache_hit_ms
   - Time spent reading successful cache result from Redis.
7. p50
   - Median latency. Typical request experience.
8. p95
   - 95th percentile latency. Tail latency used for SLA/SLO decisions.
9. p99
   - 99th percentile latency. Worst-case tail indicator.
10. cache_hit_ratio
   - Percentage of requests served from cache without full recomputation.
11. bottleneck
   - Stage that dominates latency contribution or shows high latency variance in tail.

## Folder structure
- app/: benchmark service code and Dockerfile
- monitoring/prometheus/: scrape and alert rules
- monitoring/grafana/: datasource and dashboard provisioning
- scripts/: scenario runner and report exporter
- reports/: output artifacts

## Run
1. Create environment file:
   - Windows: copy .env.example .env
   - Linux/macOS: cp .env.example .env
2. Start stack:
   - docker compose up --build -d
3. Verify service:
   - http://localhost:8000/health
4. Run spike scenarios:
   - Windows: ./scripts/run_spike.ps1
   - Linux/macOS: ./scripts/run_spike.sh
5. Fetch analysis:
   - http://localhost:8000/analysis

## Monitoring
- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin/admin)
- Dashboard: MEM-3078 Context Frame Latency

## Key endpoints
- POST /context-frame
- POST /load-test
- GET /analysis/{scenario}
- GET /analysis
- GET /metrics

## Example load-test payload
{
  "scenario": "cold",
  "cache_mode": "none",
  "parallel": false,
  "requests": 100,
  "concurrency": 10
}

## Analysis guidance
- If rag_ms contributes > 50% of total, prioritize RAG optimization or caching.
- If neo4j_ms has high p95/p99 spikes, optimize traversal and graph indexing.
- If merge_ms < 5% of total, skip merge optimization.
- If cache_hit_ms is well below 100ms and cache_hit_ratio is high, caching strategy is effective.

## Run Results (April 10, 2026)

### Scenario: cold
- sample_size: 300
- cache_hit_ratio: 0.0%

| Stage | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| Project Context | 0.00 | 0.01 | 0.06 |
| RAG Query | 25.01 | 128.35 | 728.65 |
| Neo4j Lookup | 9.43 | 56.69 | 707.64 |
| Merge | 0.00 | 0.00 | 0.04 |
| TOTAL | 36.91 | 738.44 | 787.50 |

### Scenario: warm_full
- sample_size: 300
- cache_hit_ratio: 84.33%
- cache_hit_ms: p50 2.33, p95 11.66, p99 17.27

| Stage | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| Project Context | 0.00 | 0.01 | 0.01 |
| RAG Query | 0.00 | 32.23 | 42.95 |
| Neo4j Lookup | 0.00 | 13.62 | 25.76 |
| Merge | 0.00 | 0.00 | 0.00 |
| TOTAL | 2.49 | 63.09 | 78.74 |

### Scenario: partial_rag
- sample_size: 300
- cache_hit_ratio: 86.33%

| Stage | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| Project Context | 0.00 | 0.01 | 0.03 |
| RAG Query | 0.00 | 30.15 | 46.88 |
| Neo4j Lookup | 10.07 | 23.69 | 29.92 |
| Merge | 0.00 | 0.00 | 0.00 |
| TOTAL | 17.92 | 49.96 | 80.40 |

### Scenario: parallel_full
- sample_size: 600
- cache_hit_ratio: 100.0%
- cache_hit_ms: p50 15.30, p95 861.67, p99 868.60

| Stage | p50 (ms) | p95 (ms) | p99 (ms) |
|---|---:|---:|---:|
| Project Context | 0.00 | 0.00 | 0.00 |
| RAG Query | 0.00 | 0.00 | 0.00 |
| Neo4j Lookup | 0.00 | 0.00 | 0.00 |
| Merge | 0.00 | 0.00 | 0.00 |
| TOTAL | 15.35 | 861.74 | 868.64 |

#### Why stage values are 0.00 but TOTAL/cache_hit are high
1. In `parallel_full` with `cache_mode=full`, every request was a full-frame cache hit (`cache_hit_ratio=100%`).
2. On full cache-hit path, compute stages (`project_context_ms`, `rag_ms`, `neo4j_ms`, `merge_ms`) are intentionally skipped and recorded as `0.00`.
3. `TOTAL` is measured independently from request start to response return, and includes cache retrieval + runtime overhead; it is not computed as a direct sum of those stage columns on hit-path requests.
4. Therefore, `TOTAL p50=15.35`, `TOTAL p95=861.74`, `TOTAL p99=868.64` aligns with `cache_hit_ms p50=15.30`, `p95=861.67`, `p99=868.60`, indicating tail latency is in cache-serving/infra path, not in RAG or Neo4j computation.
5. Percentiles are computed per metric independently, so p95 or p99 values should not be interpreted as row-wise additive sums.

## Final Summary (Required)

### SLA Conclusion (500 ms)
1. cold: FAIL (p95 738.44ms, p99 787.50ms)
2. warm_full: PASS (p95 63.09ms, p99 78.74ms)
3. partial_rag: PASS (p95 49.96ms, p99 80.40ms)
4. parallel_full: FAIL (p95 861.74ms, p99 868.64ms)
5. Overall conclusion: SLA is achievable for cache-effective warm traffic, but not reliably met for cold path and the current high-concurrency parallel_full run.

### Clear Bottleneck Per Scenario
1. cold: RAG + Neo4j tail spikes dominate p99 and push total latency above SLA.
2. warm_full: no dominant compute bottleneck on hits; occasional miss-path retrieval contributes limited tail.
3. partial_rag: Neo4j becomes the dominant remaining stage after RAG cache hits.
4. parallel_full: system-level cache-serving path dominates (not RAG/Neo4j compute, which are skipped at 100% hits).

### Recommendation
1. Use full-frame caching as the primary strategy.
2. Keep partial RAG cache as secondary optimization for miss-heavy or selective invalidation cases.
3. Continue Neo4j query/index optimization for cold-path and non-full-cache scenarios.

### New Finding: Infra-Level Latency Issue
1. In parallel_full, `cache_hit_ratio` is 100% and all compute stages are 0.00ms, but total/cache-hit p95 and p99 are very high.
2. This indicates an infrastructure-level bottleneck in cache-serving under load (for example Redis saturation, connection pool contention, runtime thread/event-loop pressure, or host/container resource throttling).
3. Next diagnostics should focus on Redis ops latency, connection utilization, CPU throttling, and network queueing rather than RAG/Neo4j query performance.

## Recommended Next Steps
1. Keep full Context Frame caching as primary optimization path.
2. Add Redis and host-level telemetry panels (latency, command rate, CPU, memory, connection count) to isolate parallel_full tail source.
3. Add explicit no-cache parallel scenario to measure true parallel miss-path benefit independent of full-cache hit behavior.
4. Tune Redis client pooling and app worker/event-loop settings for high-concurrency load.

## SLA decision template
- Pass if p95(total_ms) <= 500ms for warm and expected production scenarios.
- Conditional pass if only warm paths meet SLA and cold paths exceed with acceptable pre-warm strategy.
- Fail if both cold and warm p95 exceed 500ms.

## Stop and clean
- docker compose down -v
