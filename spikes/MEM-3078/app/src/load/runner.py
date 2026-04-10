import asyncio

from src.models.request_response import ContextFrameRequest, LoadTestRequest
from src.pipeline.context_frame import ContextFrameService


async def run_load_test(service: ContextFrameService, req: LoadTestRequest) -> dict:
    sem = asyncio.Semaphore(req.concurrency)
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
        async with sem:
            payload = ContextFrameRequest(
                tenant_id="tenant-a",
                project_id="project-1",
                user_query=query_templates[idx % len(query_templates)],
                cache_mode=req.cache_mode,
                parallel=req.parallel,
            )
            await service.run(payload, scenario=req.scenario)

    await asyncio.gather(*[_call(i) for i in range(req.requests)])
    return {
        "scenario": req.scenario,
        "requests": req.requests,
        "concurrency": req.concurrency,
        "cache_mode": req.cache_mode,
        "parallel": req.parallel,
    }
