# BGEM3 + PyMilvus Feasibility Report

## Scope
- Evaluate BGEM3 integration through `BGEM3EmbeddingFunction` with Milvus hybrid retrieval via `AnnSearchRequest`.
- Compare against Milvus-native hybrid strategy using BM25-generated sparse vectors + dense embeddings.
- Include latency, relevance proxy metrics, and system/container resource snapshots.

## Environment
- Milvus Host: `localhost`
- Milvus Port: `19530`
- Dataset Size: `10000` docs
- Query Set Size: `3` queries
- Iterations per query: `5`

## Performance Comparison
| Metric | BGEM3 Sparse+Dense | Native BM25+Dense |
|---|---:|---:|
| Avg latency (s) | 0.0146 | 0.0280 |
| P95 latency (s) | 0.0174 | 0.0259 |
| Top-1 accuracy | 1.000 | 1.000 |
| MRR@K | 1.000 | 1.000 |

## Resource Snapshot (End of Run)
- Python process CPU%: 0.0
- Python RSS (GB): 1.9631538391113281
- Host CPU%: 1.9
- Host RAM used %: 84.3
- Host Disk used %: 53.6
- Milvus container stats: `{'engine': 'podman', 'cpu_percent': None, 'mem_usage': '341778432', 'mem_used_gb': 0.31830596923828125, 'net_io': None, 'block_io': None, 'pids': 69}`

## Concurrent Load Test Summary
| Approach | Concurrency | Total Requests | Throughput (RPS) | Avg Latency (s) | P95 Latency (s) | Error Rate |
|---|---:|---:|---:|---:|---:|---:|
| bge_m3_sparse_dense | 1 | 1000 | 74.35 | 0.0134 | 0.0163 | 0.000 |
| milvus_native_bm25_dense | 1 | 1000 | 67.20 | 0.0148 | 0.0182 | 0.000 |
| bge_m3_sparse_dense | 10 | 1000 | 277.59 | 0.0358 | 0.0522 | 0.000 |
| milvus_native_bm25_dense | 10 | 1000 | 264.62 | 0.0375 | 0.0477 | 0.000 |
| bge_m3_sparse_dense | 25 | 1000 | 405.29 | 0.0605 | 0.0950 | 0.000 |
| milvus_native_bm25_dense | 25 | 1000 | 315.49 | 0.0774 | 0.1395 | 0.000 |

## BGEM3 vs BM25 CPU Comparison

### What was measured
- Host CPU% snapshots at load-test start/end for each approach and concurrency level.
- Python process CPU% and memory snapshots during sequential and load-test phases.

### CPU observations from your run
- **Concurrency 1**:
  - BGEM3 host CPU snapshot avg ≈ `(47.1 + 25.0) / 2 = 36.05%`
  - BM25 host CPU snapshot avg ≈ `(11.3 + 7.4) / 2 = 9.35%`
  - Observation: BGEM3 shows higher host CPU at low concurrency in this run.
- **Concurrency 10**:
  - BGEM3 host CPU snapshot avg ≈ `7.85%`
  - BM25 host CPU snapshot avg ≈ `7.10%`
  - Observation: CPU profile is very close.
- **Concurrency 25**:
  - BGEM3 host CPU snapshot avg ≈ `10.05%`
  - BM25 host CPU snapshot avg ≈ `76.95%`
  - Observation: BM25 shows a strong spike at high concurrency in this run.

### Throughput + CPU efficiency interpretation
- At `concurrency=25`, BGEM3 delivers higher throughput (`405.29 RPS` vs `315.49 RPS`) with much lower observed host CPU snapshots, indicating better effective CPU efficiency for this test window.
- At `concurrency=10`, both approaches are similar in host CPU, but BGEM3 still has better throughput and latency.
- At `concurrency=1`, BGEM3 is faster but appears to consume more host CPU in sampled snapshots.

### Important caveats
- `milvus_container.cpu_percent` is `null` in this run (Podman stats format), so true container-only CPU comparison is incomplete.
- `python_cpu_percent` is mostly `0.0` because metrics are sampled snapshots, not continuous profiling.
- Host CPU% includes other system/background activity; repeat runs and averaging are recommended for stable conclusions.

### Practical conclusion
- **For this benchmark run, BGEM3 sparse+dense is CPU-competitive and generally more performance-efficient at moderate/high concurrency, with better latency and higher throughput.**
- For production sign-off, run at least 3 repeated load cycles and compare median CPU/latency/throughput across runs.

## Benefits
- BGEM3 sparse+dense provides stronger lexical+semantic control and consistent query representation.
- Milvus-native BM25 reduces sparse embedding preprocessing in application code.
- Hybrid reranking (`RRFRanker`) improves robustness across lexical and semantic mismatch cases.

## Drawbacks
- BGEM3 sparse+dense increases CPU and memory overhead in the client during embedding generation.
- Native BM25 relevance depends on analyzer/tokenization behavior and text quality.
- Both approaches require index tuning and capacity testing for production-scale workloads.

## Production Suitability Assessment
- Recommendation: **Go for relevance-focused workloads**
- Rationale: Decision is based on observed p95 latency, top-1 relevance proxy, and host/container resource pressure at evaluation time.
- Suggested Next Steps:
  - Run with a production-like corpus and query logs to validate quality deltas.
  - Add concurrent load testing (e.g., 10-100 QPS) and monitor tail latency/SLOs.
  - Tune index/search params and consider GPU/offline embedding for scale efficiency.
