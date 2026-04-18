async def fetch_project_context(tenant_id: str, project_id: str) -> dict:
    return {
        "tenant_id": tenant_id,
        "project_id": project_id,
        "project_context": {
            "name": "enterprise-memory-spike",
            "features": ["planning", "context-frame", "monitoring"],
            "objectives": [
                "reduce planning latency tail",
                "preserve retrieval quality with cache",
                "support graph-aware recommendations",
            ],
            "constraints": {
                "sla_ms": 500,
                "target_percentile": "p95",
            },
        },
    }


def merge_context_frame(project_context: dict, rag_result: dict, journey_result: dict) -> dict:
    return {
        "project": project_context,
        "rag": rag_result,
        "journey": journey_result,
        "assembled": True,
    }
