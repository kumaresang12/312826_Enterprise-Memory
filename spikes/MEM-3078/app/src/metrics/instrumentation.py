from collections import defaultdict
from time import perf_counter
from typing import DefaultDict

from prometheus_client import Counter, Histogram


STAGE_HISTOGRAM_MS = Histogram(
    "context_frame_stage_duration_ms",
    "Latency per context-frame stage in milliseconds",
    ["stage", "scenario"],
    buckets=(5, 10, 20, 40, 60, 100, 150, 200, 300, 500, 800, 1000, 1500, 2000),
)

REQUEST_TOTAL_MS = Histogram(
    "context_frame_total_duration_ms",
    "Total context-frame duration in milliseconds",
    ["scenario"],
    buckets=(50, 100, 150, 200, 300, 400, 500, 700, 900, 1200, 1500, 2000),
)

CACHE_HIT_COUNTER = Counter(
    "context_frame_cache_hits_total",
    "Count of context-frame cache hits",
    ["scenario", "cache_mode"],
)

CACHE_MISS_COUNTER = Counter(
    "context_frame_cache_misses_total",
    "Count of context-frame cache misses",
    ["scenario", "cache_mode"],
)

REQUEST_COUNTER = Counter(
    "context_frame_requests_total",
    "Total context-frame requests",
    ["scenario", "cache_mode"],
)


class InMemoryLatencyStore:
    def __init__(self) -> None:
        self._rows: DefaultDict[str, list[dict]] = defaultdict(list)

    def add(self, scenario: str, row: dict) -> None:
        self._rows[scenario].append(row)

    def get(self, scenario: str) -> list[dict]:
        return self._rows.get(scenario, [])

    def all(self) -> dict[str, list[dict]]:
        return dict(self._rows)


latency_store = InMemoryLatencyStore()


class Timer:
    def __init__(self) -> None:
        self._start = perf_counter()

    def elapsed_ms(self) -> float:
        return (perf_counter() - self._start) * 1000.0
