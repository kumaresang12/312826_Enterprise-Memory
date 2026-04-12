# Metrics README

This folder contains retrieval evaluation outputs for non-graph, graph-assisted, and Milvus Graph RAG methods.

## Files

- `chunk_id_accuracy_metrics.json`: Raw metrics payload with summary and per-query rows for all three methods.
- `chunk_id_accuracy_report.md`: Detailed per-query markdown report.
- `final_retrieval_evaluation_report.md`: Executive summary report for quick review.

## Metric Definitions

- `raw_accuracy`: Top-1 binary accuracy for non-graph retrieval.
- `graph_accuracy`: Top-1 binary accuracy for graph-assisted retrieval.
- `raw_hit_at_k`: Hit@k for non-graph retrieval.
- `graph_hit_at_k`: Hit@k for graph-assisted retrieval.
- `milvus_graph_rag_accuracy`: Top-1 binary accuracy for Milvus Graph RAG-style retrieval.
- `milvus_graph_rag_hit_at_k`: Hit@k for Milvus Graph RAG-style retrieval.

### Binary Rule

Per query scoring uses expected chunk ID:
- `1` if predicted top chunk ID equals `expected_chunk_id`
- `0` otherwise

## Notes

- Graph retrieval uses Neo4j candidate filtering before Milvus ranking.
- Non-graph retrieval searches directly in Milvus without graph filtering.