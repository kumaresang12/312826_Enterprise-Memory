# Description

Evaluate the feasibility of implementing Hybrid Search using pymilvus with BGEM3EmbeddingFunction and AnnSearchRequest.

Addition: Also evaluate the feasibility of implementing Hybrid Search using Milvus native capabilities with sparse and dense vectors, without relying on BGEM3, to compare integration and performance trade-offs.

# JIRA Ticket

https://acn-reinvention-ai.atlassian.net/browse/RIAI-1564?atlOrigin=eyJpIjoiY2NjNzRjMjU5MDM5NDE1OTljODRmMGZjYWM3MTlhZGYiLCJwIjoiaiJ9

# Run Instructions

## 1) Start Milvus with Docker Compose

```powershell
docker compose up -d
```

Check services:

```powershell
docker compose ps
```

## 2) Run the feasibility evaluation script
Install Python dependencies (once):

```powershell
pip install -r .\requirements.txt
```

Then run:

```powershell
python .\bge_m3_feasibility_eval.py --cleanup
```

## Optional: high-load run

```powershell
python .\bge_m3_feasibility_eval.py --doc-count 10000 --iterations 10 --warmup 2 --concurrency-levels "1,10,25" --load-total-requests 1000 --metrics-log-sample-rate 1 --cleanup
```

## Output files
Generated in `reports\`:
- `bge_m3_feasibility_metrics.json`
- `bge_m3_feasibility_report.md`
- `bge_m3_cpu_metrics_log.jsonl`

## Important metrics (latest run)

Based on `reports/bge_m3_feasibility_metrics.json` for:
- `documents=10000`
- `queries=3`
- `iterations=5`
- `concurrency=1,10,25`
- `load_total_requests=1000`

### Core comparison
| Metric | BGEM3 Sparse+Dense | Native BM25+Dense |
|---|---:|---:|
| Avg latency (s) | 0.0146 | 0.0280 |
| P95 latency (s) | 0.0174 | 0.0259 |
| Top-1 accuracy | 1.000 | 1.000 |
| MRR@K | 1.000 | 1.000 |

### Load test highlights
| Concurrency | BGEM3 Throughput (RPS) | BM25 Throughput (RPS) | BGEM3 P95 (s) | BM25 P95 (s) |
|---:|---:|---:|---:|---:|
| 1 | 74.35 | 67.20 | 0.0163 | 0.0182 |
| 10 | 277.59 | 264.62 | 0.0522 | 0.0477 |
| 25 | 405.29 | 315.49 | 0.0950 | 0.1395 |

### Resource snapshot (end of run)
- Python RSS: `1.963 GB`
- Host RAM used: `84.3%`
- Milvus container memory: `0.318 GB`

## Performance Comparison on load test (2000 requests)

| Metric              | BGEM3 Sparse+Dense | Native BM25+Dense |
|---------------------|--------------------|-------------------|
| Avg latency (s)     | 0.0130             | 0.0131            |
| P95 latency (s)     | 0.0152             | 0.0160            |

Python process CPU%: 30.9

Python RSS (GB): 1.3011474609375

Host CPU%: 91.1

Host RAM used %: 87.7

Host Disk used %: 56.8

BGEM3 Sparse Dense host CPU snapshot avg ≈ (47.1 + 25.0) / 2 = 36.05%

BM25 host CPU snapshot avg ≈ (11.3 + 7.4) / 2 = 9.35%


## Stop Milvus (when done)

```powershell
docker compose down -v
```

## Advantage
- BGEM3 sparse+dense provides stronger lexical+semantic control and consistent query representation.
- Hybrid reranking (`RRFRanker`) improves robustness across lexical and semantic mismatch cases.
## Drawbacks
- BGEM3 sparse+dense increases CPU and memory overhead in the client during embedding generation.
- Docker build is taking too much time for installing the pytorch requirement

## Production Requirement
- If we use BGEM3 Sparse + Dense in production, the BGEM3 embedding model must run on a separate cluster (dedicated embedding inference service).
- The main microservice should call this embedding service asynchronously or through a queue/cache layer so embedding workload does not become a bottleneck.
- Apply autoscaling and independent resource limits for the embedding cluster to isolate CPU/RAM pressure from the core application path.
- We should host the custom embedding model using vLLM or SGLang as the model-serving layer.
- We should integrate the embedding endpoint with LiteLLM to enforce tenant separation, routing, and policy isolation per tenant.