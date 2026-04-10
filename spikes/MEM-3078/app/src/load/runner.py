import asyncio

from src.models.request_response import ContextFrameRequest, LoadTestRequest
from src.pipeline.context_frame import ContextFrameService


async def run_load_test(service: ContextFrameService, req: LoadTestRequest) -> dict:
    query_templates = [
        (
            "Generate an enterprise planning summary for project-1 with milestones, dependencies, and critical-path risks.\n"
            "Also recommend next actions for tenant-a considering cache behavior and graph journey history."
        ),
        (
            "Prepare a context frame for release-readiness planning with rollout checkpoints and ownership handoffs.\n"
            "Include bottleneck analysis from retrieval layers and suggest mitigation for p95 latency spikes."
        ),
        (
            "Draft a delivery plan update using journey history to prioritize unresolved blockers and sequencing.\n"
            "Return concise recommendations balancing retrieval quality, cache hit ratio, and SLA compliance."
        ),
    ]

    async def _call(idx: int) -> None:
        payload = ContextFrameRequest(
            tenant_id="tenant-a",
            project_id="project-1",
            user_query=query_templates[idx % len(query_templates)],
            cache_mode=req.cache_mode,
            parallel=req.parallel,
        )
        await service.run(payload, scenario=req.scenario)

    queue: asyncio.Queue[int | None] = asyncio.Queue()

    async def _worker() -> None:
        while True:
            idx = await queue.get()
            try:
                if idx is None:
                    return
                await _call(idx)
            finally:
                queue.task_done()

    workers = [asyncio.create_task(_worker()) for _ in range(req.concurrency)]

    for i in range(req.requests):
        await queue.put(i)

    for _ in range(req.concurrency):
        await queue.put(None)

    await queue.join()
    await asyncio.gather(*workers)

    return {
        "scenario": req.scenario,
        "requests": req.requests,
        "concurrency": req.concurrency,
        "cache_mode": req.cache_mode,
        "parallel": req.parallel,
    }
