from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from src.load.runner import run_load_test
from src.metrics.analysis import build_scenario_report
from src.metrics.instrumentation import latency_store
from src.models.request_response import ContextFrameRequest, LoadTestRequest
from src.pipeline.context_frame import ContextFrameService


@asynccontextmanager
async def lifespan(_app: FastAPI):
    service = ContextFrameService()
    await service.initialize()
    _app.state.context_service = service
    yield
    await service.close()


app = FastAPI(title="Context Frame Retrieval Latency Spike", lifespan=lifespan)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.get("/metrics")
async def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)


@app.post("/context-frame")
async def context_frame(req: ContextFrameRequest):
    svc: ContextFrameService = app.state.context_service
    result = await svc.run(req, scenario="manual")
    return result.model_dump()


@app.post("/load-test")
async def load_test(req: LoadTestRequest):
    svc: ContextFrameService = app.state.context_service
    summary = await run_load_test(svc, req)
    rows = latency_store.get(req.scenario)
    report = build_scenario_report(req.scenario, rows)
    return {"summary": summary, "report": report.model_dump()}


@app.get("/analysis/{scenario}")
async def analysis_by_scenario(scenario: str):
    rows = latency_store.get(scenario)
    report = build_scenario_report(scenario, rows)
    return report.model_dump()


@app.get("/analysis")
async def analysis_all():
    all_rows = latency_store.all()
    output = {}
    for scenario, rows in all_rows.items():
        output[scenario] = build_scenario_report(scenario, rows).model_dump()
    return JSONResponse(content=output)
