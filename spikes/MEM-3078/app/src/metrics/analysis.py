from __future__ import annotations

from typing import Iterable

from src.models.request_response import Percentiles, ScenarioReport, StagePercentiles


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    sorted_values = sorted(values)
    if len(sorted_values) == 1:
        return round(sorted_values[0], 2)

    rank = (p / 100.0) * (len(sorted_values) - 1)
    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)
    weight = rank - lower
    value = sorted_values[lower] * (1.0 - weight) + sorted_values[upper] * weight
    return round(value, 2)


def percentile_block(values: Iterable[float]) -> Percentiles:
    v = list(values)
    return Percentiles(
        p50=_percentile(v, 50),
        p95=_percentile(v, 95),
        p99=_percentile(v, 99),
    )


def build_scenario_report(scenario: str, rows: list[dict]) -> ScenarioReport:
    cache_ratio = 0.0
    if rows:
        hits = sum(1 for r in rows if r.get("cache_hit"))
        cache_ratio = round((hits / len(rows)) * 100.0, 2)

    cache_ms_values = [
        r["cache_hit_ms"]
        for r in rows
        if r.get("cache_hit") and r.get("cache_hit_ms") is not None
    ]

    return ScenarioReport(
        scenario=scenario,
        sample_size=len(rows),
        cache_hit_ratio=cache_ratio,
        stage_percentiles=StagePercentiles(
            project_context_ms=percentile_block(r["project_context_ms"] for r in rows),
            rag_ms=percentile_block(r["rag_ms"] for r in rows),
            neo4j_ms=percentile_block(r["neo4j_ms"] for r in rows),
            merge_ms=percentile_block(r["merge_ms"] for r in rows),
            total_ms=percentile_block(r["total_ms"] for r in rows),
            cache_hit_ms=percentile_block(cache_ms_values) if cache_ms_values else None,
        ),
    )
