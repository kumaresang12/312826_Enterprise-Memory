"""OTel span helpers for Enterprise Memory LLM token usage observability.

Each LLM call that incurs token cost emits a child span named 'llm.token_usage'
with token counts, cost, latency, and identity attributes so HyperDX can surface
USD spend by tenant, model, user, and purpose without depending on the Kafka
control-team event pipeline.
"""

from opentelemetry import trace as otel_trace

_tracer = otel_trace.get_tracer("enterprise-memory")


def record_token_usage(
    *,
    purpose: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    cost_usd: float | str,
    latency_ms: int,
    tenant_id: str = "",
    user_id: str = "",
) -> None:
    """Emit a llm.token_usage span for one LLM call.

    purpose values (from event catalogue):
      answer_generation, chunk_reranking, ingestion_embedding,
      arc_query_optimization, arc_entity_selection, method_one_sa_selection
    """
    with _tracer.start_as_current_span("llm.token_usage") as span:
        span.set_attribute("token.purpose", str(purpose))
        span.set_attribute("token.model", str(model))
        span.set_attribute("token.prompt_tokens", int(prompt_tokens))
        span.set_attribute("token.completion_tokens", int(completion_tokens))
        span.set_attribute("token.total_tokens", int(total_tokens))
        span.set_attribute("token.cost_usd", float(cost_usd) if cost_usd else 0.0)
        span.set_attribute("token.latency_ms", int(latency_ms))
        span.set_attribute("token.tenant_id", str(tenant_id))
        span.set_attribute("token.user_id", str(user_id))
