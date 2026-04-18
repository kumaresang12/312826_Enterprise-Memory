# MEM-3078 Latency Report

## Scenario: cold

| Stage | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Project Context | 0.0 | 0.01 | 0.06 |
| RAG Query | 25.01 | 128.35 | 728.65 |
| Neo4j Lookup | 9.43 | 56.69 | 707.64 |
| Merge | 0.0 | 0.0 | 0.04 |
| TOTAL | 36.91 | 738.44 | 787.5 |

Cache hit ratio: 0.0%

## Scenario: warm_full

| Stage | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Project Context | 0.0 | 0.01 | 0.01 |
| RAG Query | 0.0 | 32.23 | 42.95 |
| Neo4j Lookup | 0.0 | 13.62 | 25.76 |
| Merge | 0.0 | 0.0 | 0.0 |
| TOTAL | 2.49 | 63.09 | 78.74 |

Cache hit ratio: 84.33%

## Scenario: partial_rag

| Stage | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Project Context | 0.0 | 0.01 | 0.03 |
| RAG Query | 0.0 | 30.15 | 46.88 |
| Neo4j Lookup | 10.07 | 23.69 | 29.92 |
| Merge | 0.0 | 0.0 | 0.0 |
| TOTAL | 17.92 | 49.96 | 80.4 |

Cache hit ratio: 86.33%

## Scenario: parallel_full

| Stage | p50 | p95 | p99 |
| --- | --- | --- | --- |
| Project Context | 0.0 | 0.0 | 0.0 |
| RAG Query | 0.0 | 0.0 | 0.0 |
| Neo4j Lookup | 0.0 | 0.0 | 0.0 |
| Merge | 0.0 | 0.0 | 0.0 |
| TOTAL | 15.35 | 861.74 | 868.64 |

Cache hit ratio: 100.0%
