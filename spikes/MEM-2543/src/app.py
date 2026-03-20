import logging

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from src.configuration.config import STAGING_DIR
from src.schema.models import (
    ExpansionRequest,
    ExpansionResponse,
    HealthResponse,
    IngestionSummary,
    RAGExpansionRequest,
)
from src.services.milvus_service import (
    check_milvus_health,
    create_all_collections,
    get_collection_stats,
    get_milvus_client,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="Method One Spike", version="0.1.0")


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    milvus_ok = check_milvus_health()
    return HealthResponse(
        status="healthy" if milvus_ok else "degraded",
        milvus="healthy" if milvus_ok else "unhealthy",
    )


# ---------------------------------------------------------------------------
# Ingest endpoints
# ---------------------------------------------------------------------------


@app.post("/ingest/prepare", response_model=IngestionSummary)
def ingest_prepare() -> IngestionSummary:
    """Run preparation pipeline: extract graph, parse content, stage chunks.

    No AWS credentials required.
    """
    from src.services.ingestion_service import run_prepare_pipeline

    try:
        return run_prepare_pipeline()
    except Exception as e:
        logger.exception("Prepare pipeline failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/ingest/collections")
def ingest_collections() -> dict:
    """Create Milvus collection schemas."""
    try:
        client = get_milvus_client()
        results = create_all_collections(client)
        return {"collections": results}
    except Exception as e:
        logger.exception("Collection creation failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/ingest/embed-and-insert")
def ingest_embed_and_insert() -> dict:
    """Embed staged chunks and insert into Milvus.

    REQUIRES AWS credentials.
    """
    from src.services.ingestion_service import run_embed_pipeline

    try:
        client = get_milvus_client()
        results = run_embed_pipeline(client)
        return {"results": results}
    except Exception as e:
        logger.exception("Embed pipeline failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/ingest/status")
def ingest_status() -> dict:
    """Collection stats and staging file existence."""
    try:
        client = get_milvus_client()
        collections = get_collection_stats(client)
    except Exception:
        logger.exception("Failed to get collection stats")
        collections = {"error": "Could not connect to Milvus"}

    staging_files = {}
    for name in [
        "methods_prepared.jsonl",
        "deliverables_prepared.jsonl",
        "sa_prepared.jsonl",
        "spike_graph.gpickle",
    ]:
        path = STAGING_DIR / name
        staging_files[name] = {
            "exists": path.exists(),
            "size_bytes": path.stat().st_size if path.exists() else 0,
        }

    return {"collections": collections, "staging_files": staging_files}


# ---------------------------------------------------------------------------
# Graph endpoints
# ---------------------------------------------------------------------------


@app.get("/graph/stats")
def graph_stats() -> dict:
    """Node/edge counts by type."""
    from src.services.graph_service import get_graph_stats, load_graph

    try:
        G = load_graph()
        return get_graph_stats(G)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Graph not found. Run POST /ingest/prepare first.",
        )


@app.get("/graph/method-groups")
def graph_method_groups() -> dict:
    """All method groups with method counts."""
    from src.services.graph_service import get_all_method_groups, load_graph

    try:
        G = load_graph()
        groups = get_all_method_groups(G)
        return {"count": len(groups), "groups": groups}
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Graph not found. Run POST /ingest/prepare first.",
        )


# ---------------------------------------------------------------------------
# Content endpoints
# ---------------------------------------------------------------------------


@app.get("/content/{nid}")
def content_lookup(nid: int, section_type: str | None = None) -> dict:
    """Lookup content for a nid from staged JSONL."""
    try:
        store = _get_content_store()
        if not store.has_content(nid):
            raise HTTPException(status_code=404, detail=f"No content for nid={nid}")

        if section_type:
            text = store.get_text(nid, section_type)
            return {
                "nid": nid,
                "title": store.get_title(nid),
                "section_type": section_type,
                "text": text,
            }

        chunks = store.get_chunks(nid)
        sections = {}
        for c in chunks:
            sections.setdefault(c.section_type, []).append(c.text)
        return {
            "nid": nid,
            "title": store.get_title(nid),
            "sections": {k: "\n\n".join(v) for k, v in sections.items()},
        }
    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Staging files not found. Run POST /ingest/prepare first.",
        )


# ---------------------------------------------------------------------------
# Expansion endpoints
# ---------------------------------------------------------------------------


@app.post("/expand", response_model=ExpansionResponse)
def expand(request: ExpansionRequest) -> ExpansionResponse:
    """Run expansion pipeline with configurable decider."""
    from src.services.decision_functions import (
        AcceptAllDecider,
        GroundTruthDecider,
        KeywordDecider,
        LLMDecider,
    )
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import (
        get_all_method_groups,
        get_sa_method_groups,
        get_sa_method_nids,
        load_graph,
    )

    try:
        G = load_graph()
        store = _get_content_store()

        # Build decider
        if request.decider == "ground_truth":
            if not request.sa_title:
                raise HTTPException(
                    status_code=400,
                    detail="sa_title required for ground_truth decider",
                )
            sa_nids = get_sa_method_nids(G, request.sa_title)
            sa_groups = get_sa_method_groups(G, request.sa_title)
            if not sa_nids:
                raise HTTPException(
                    status_code=404, detail=f"SA not found: {request.sa_title}"
                )
            decider = GroundTruthDecider(sa_nids, sa_groups)
            decider_name = "ground_truth"
        elif request.decider == "keyword":
            decider = KeywordDecider()
            decider_name = "keyword"
        elif request.decider == "llm":
            decider = LLMDecider(use_descriptions=request.use_descriptions)
            decider_name = "llm"
        else:
            decider = AcceptAllDecider()
            decider_name = "accept_all"

        # Apply HyDE query transformation if requested
        effective_query = request.query
        if request.use_hyde and decider_name not in ("ground_truth", "accept_all"):
            from src.services.query_transform import augment_query_with_hyde

            effective_query = augment_query_with_hyde(request.query)

        # Determine groups
        if request.method_groups:
            selected_groups = request.method_groups
        elif request.decider == "ground_truth" and request.sa_title:
            selected_groups = sorted(get_sa_method_groups(G, request.sa_title))
        else:
            all_groups = get_all_method_groups(G)
            selected_groups = decider.scope_method_groups(effective_query, all_groups)

        engine = ExpansionEngine(G, store, decider)

        # Determine expansion mode
        expansion_mode = request.expansion_mode
        if expansion_mode is None:
            # Auto-route based on query (use original query for routing, not HyDE)
            from src.services.query_router import route_query

            route = route_query(
                request.query, G, use_llm=(decider_name == "llm")
            )
            expansion_mode = route.mode
            if route.target_deliverable_nid and not request.target_deliverable_nid:
                request.target_deliverable_nid = route.target_deliverable_nid

        if expansion_mode == "backward" and request.target_deliverable_nid:
            result = engine.run_backward(effective_query, request.target_deliverable_nid)
        elif expansion_mode == "hybrid" and request.target_deliverable_nid:
            result = engine.run_hybrid(
                effective_query, selected_groups, request.target_deliverable_nid
            )
        else:
            result = engine.run(effective_query, selected_groups)

        return ExpansionResponse(result=result, decider_used=decider_name)

    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Graph or staging files not found. Run POST /ingest/prepare first.",
        )
    except Exception as e:
        logger.exception("Expansion failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Evaluation endpoints
# ---------------------------------------------------------------------------


@app.get("/evaluate/ground-truth/{sa_title}")
def evaluate_ground_truth(sa_title: str) -> dict:
    """Extract ground truth for a named Standard Approach."""
    from src.evaluation.ground_truth import extract_ground_truth, build_sa_query
    from src.services.graph_service import load_graph

    try:
        G = load_graph()
        truth = extract_ground_truth(G, sa_title)
        if not truth.method_nids:
            raise HTTPException(status_code=404, detail=f"SA not found: {sa_title}")
        return {
            "sa_title": truth.sa_title,
            "method_count": len(truth.method_nids),
            "method_groups": sorted(truth.method_groups),
            "phases": {k: len(v) for k, v in truth.phases.items()},
            "deliverable_count": len(truth.deliverable_nids),
            "cross_cutting_count": len(truth.cross_cutting_nids),
            "variant_count": len(truth.variant_nids),
            "query": build_sa_query(sa_title),
        }
    except HTTPException:
        raise
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail="Graph not found. Run POST /ingest/prepare first."
        )


@app.get("/evaluate/ground-truth")
def evaluate_all_ground_truths() -> dict:
    """List all 27 SAs with method counts."""
    from src.evaluation.ground_truth import extract_all_ground_truths
    from src.services.graph_service import load_graph

    try:
        G = load_graph()
        truths = extract_all_ground_truths(G)
        return {
            "count": len(truths),
            "standard_approaches": {
                title: {
                    "method_count": len(gt.method_nids),
                    "group_count": len(gt.method_groups),
                    "variant_count": len(gt.variant_nids),
                }
                for title, gt in sorted(truths.items())
            },
        }
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail="Graph not found. Run POST /ingest/prepare first."
        )


@app.post("/evaluate/expansion")
def evaluate_expansion(request: ExpansionRequest) -> dict:
    """Run expansion + evaluate against SA ground truth.

    Requires sa_title in request.
    """
    from src.evaluation.evaluator import Evaluator
    from src.evaluation.ground_truth import build_sa_query, extract_ground_truth
    from src.services.decision_functions import (
        AcceptAllDecider,
        GroundTruthDecider,
        KeywordDecider,
        LLMDecider,
    )
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import get_all_method_groups, load_graph

    if not request.sa_title:
        raise HTTPException(status_code=400, detail="sa_title required for evaluation")

    try:
        G = load_graph()
        store = _get_content_store()
        truth = extract_ground_truth(G, request.sa_title)
        if not truth.method_nids:
            raise HTTPException(
                status_code=404, detail=f"SA not found: {request.sa_title}"
            )

        # Use SA query if no custom query
        query = request.query or build_sa_query(request.sa_title)

        # Apply HyDE query transformation if requested
        effective_query = query
        if request.use_hyde and request.decider not in ("ground_truth", "accept_all"):
            from src.services.query_transform import augment_query_with_hyde

            effective_query = augment_query_with_hyde(query)

        # Build decider
        if request.decider == "ground_truth":
            decider = GroundTruthDecider(truth.method_nids, truth.method_groups)
            selected = sorted(truth.method_groups)
            decider_name = "ground_truth"
        elif request.decider == "keyword":
            decider = KeywordDecider()
            all_groups = get_all_method_groups(G)
            selected = decider.scope_method_groups(effective_query, all_groups)
            decider_name = "keyword"
        elif request.decider == "llm":
            decider = LLMDecider(use_descriptions=request.use_descriptions)
            all_groups = get_all_method_groups(G)
            selected = decider.scope_method_groups(effective_query, all_groups)
            decider_name = "llm"
        else:
            decider = AcceptAllDecider()
            all_groups = get_all_method_groups(G)
            selected = decider.scope_method_groups(effective_query, all_groups)
            decider_name = "accept_all"

        if request.method_groups:
            selected = request.method_groups

        engine = ExpansionEngine(G, store, decider)
        result = engine.run(effective_query, selected)

        evaluator = Evaluator(G)
        ev = evaluator.evaluate(result, truth, decider_name)

        return {
            "expansion": {
                "method_count": result.method_count,
                "selected_groups": result.selected_groups,
                "stats": result.stats,
            },
            "evaluation": ev.model_dump(),
            "decider_stats": decider.stats if hasattr(decider, "stats") else {},
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Evaluation failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/evaluate/benchmark")
def evaluate_benchmark(decider: str = "llm") -> dict:
    """Run all 5 benchmarks."""
    from src.evaluation.benchmarks import BenchmarkRunner
    from src.services.graph_service import load_graph

    try:
        G = load_graph()
        store = _get_content_store()
        runner = BenchmarkRunner(G, store)
        return runner.run_all(decider)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Graph or staging files not found. Run POST /ingest/prepare first.",
        )
    except Exception as e:
        logger.exception("Benchmark failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# RAG expansion endpoints
# ---------------------------------------------------------------------------


@app.post("/expand/rag")
def expand_rag(request: RAGExpansionRequest) -> dict:
    """Run RAG-first expansion pipeline."""
    from src.services.graph_service import load_graph
    from src.services.milvus_service import get_milvus_client
    from src.services.rag_expansion_engine import RAGExpansionEngine

    try:
        G = load_graph()
        store = _get_content_store()
        client = get_milvus_client()

        engine = RAGExpansionEngine(
            G=G,
            content_store=store,
            milvus_client=client,
            top_n=request.top_n,
            max_completion_hops=request.max_completion_hops,
            use_hyde=request.use_hyde,
        )

        output = engine.run(request.query)

        return {
            "result": output.result.model_dump(),
            "raw_query": output.raw_query,
            "hyde_query": output.hyde_query,
            "top_n_used": output.top_n_used,
            "retrieval_hit_count": len(output.retrieval_hits),
            "provenance_summary": {
                source: sum(1 for s in output.provenance.values() if s == source)
                for source in set(output.provenance.values())
            },
            "llm_calls_made": output.llm_calls_made,
            "variant_decisions": output.variant_decisions,
            "method_count": output.result.method_count,
        }

    except Exception as e:
        logger.exception("RAG expansion failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/evaluate/rag")
def evaluate_rag(request: RAGExpansionRequest) -> dict:
    """Run RAG expansion + evaluate against SA ground truth."""
    from src.evaluation.evaluator import Evaluator
    from src.evaluation.ground_truth import build_sa_query, extract_ground_truth
    from src.services.graph_service import load_graph
    from src.services.milvus_service import get_milvus_client
    from src.services.rag_expansion_engine import RAGExpansionEngine

    if not request.sa_title:
        raise HTTPException(status_code=400, detail="sa_title required for evaluation")

    try:
        G = load_graph()
        store = _get_content_store()
        client = get_milvus_client()
        truth = extract_ground_truth(G, request.sa_title)
        if not truth.method_nids:
            raise HTTPException(
                status_code=404, detail=f"SA not found: {request.sa_title}"
            )

        query = request.query or build_sa_query(request.sa_title)

        engine = RAGExpansionEngine(
            G=G,
            content_store=store,
            milvus_client=client,
            top_n=request.top_n,
            max_completion_hops=request.max_completion_hops,
            use_hyde=request.use_hyde,
        )

        output = engine.run(query)

        evaluator = Evaluator(G)
        ev = evaluator.evaluate(output.result, truth, "rag")

        return {
            "expansion": {
                "method_count": output.result.method_count,
                "selected_groups": output.result.selected_groups,
                "stats": output.result.stats,
            },
            "evaluation": ev.model_dump(),
            "rag_metadata": {
                "raw_query": output.raw_query,
                "hyde_query": output.hyde_query,
                "top_n_used": output.top_n_used,
                "retrieval_hit_count": len(output.retrieval_hits),
                "provenance_summary": {
                    source: sum(1 for s in output.provenance.values() if s == source)
                    for source in set(output.provenance.values())
                },
                "llm_calls_made": output.llm_calls_made,
                "variant_decisions": output.variant_decisions,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("RAG evaluation failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Synthesis endpoints
# ---------------------------------------------------------------------------


class SynthesisRequest(BaseModel):
    query: str
    method_groups: list[str] | None = None
    decider: str = "llm"
    sa_title: str | None = None
    contextualize: bool = True


class CompareRequest(BaseModel):
    query: str
    method_groups: list[str] | None = None
    decider: str = "llm"
    sa_title: str | None = None
    contextualize: bool = True


@app.post("/synthesize")
def synthesize(request: SynthesisRequest, format: str | None = None) -> dict:
    """Run expansion + deterministic grounded synthesis.

    Returns PlanBuildResult (plan + flat_plan + validation).
    Use ?format=flat to return only the flat JSON array.
    """
    from src.services.decision_functions import (
        AcceptAllDecider,
        GroundTruthDecider,
        KeywordDecider,
        LLMDecider,
    )
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import (
        get_all_method_groups,
        get_sa_method_groups,
        get_sa_method_nids,
        load_graph,
    )
    from src.services.synthesis_service import SynthesisService

    try:
        G = load_graph()
        store = _get_content_store()

        # Build decider
        if request.decider == "ground_truth":
            if not request.sa_title:
                raise HTTPException(
                    status_code=400, detail="sa_title required for ground_truth decider"
                )
            sa_nids = get_sa_method_nids(G, request.sa_title)
            sa_groups = get_sa_method_groups(G, request.sa_title)
            if not sa_nids:
                raise HTTPException(
                    status_code=404, detail=f"SA not found: {request.sa_title}"
                )
            decider = GroundTruthDecider(sa_nids, sa_groups)
        elif request.decider == "keyword":
            decider = KeywordDecider()
        elif request.decider == "llm":
            decider = LLMDecider()
        else:
            decider = AcceptAllDecider()

        # Determine groups
        if request.method_groups:
            selected_groups = request.method_groups
        elif request.sa_title:
            selected_groups = sorted(get_sa_method_groups(G, request.sa_title))
        else:
            all_groups = get_all_method_groups(G)
            selected_groups = decider.scope_method_groups(request.query, all_groups)

        # Expand
        engine = ExpansionEngine(G, store, decider)
        expansion = engine.run(request.query, selected_groups)

        # Synthesize (deterministic)
        service = SynthesisService(G, store)
        build_result = service.synthesize_grounded(
            expansion,
            request.query,
            sa_title=request.sa_title,
            contextualize=request.contextualize,
        )

        # Flat format shortcut
        if format == "flat":
            return {"flat_plan": build_result.flat_plan}

        return {
            "plan": build_result.plan.model_dump(),
            "flat_plan": build_result.flat_plan,
            "validation": build_result.validation.model_dump(),
            "description_source": build_result.description_source,
            "expansion_stats": {
                "method_count": expansion.method_count,
                "selected_groups": expansion.selected_groups,
            },
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Synthesis failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/synthesize/compare")
def synthesize_compare(request: CompareRequest) -> dict:
    """Run deterministic grounded vs LLM ungrounded comparison."""
    from src.services.decision_functions import (
        AcceptAllDecider,
        GroundTruthDecider,
        KeywordDecider,
        LLMDecider,
    )
    from src.services.expansion_engine import ExpansionEngine
    from src.services.graph_service import (
        get_all_method_groups,
        get_sa_method_groups,
        get_sa_method_nids,
        load_graph,
    )
    from src.services.synthesis_service import SynthesisService

    try:
        G = load_graph()
        store = _get_content_store()

        # Build decider
        if request.decider == "ground_truth":
            if not request.sa_title:
                raise HTTPException(
                    status_code=400, detail="sa_title required for ground_truth decider"
                )
            sa_nids = get_sa_method_nids(G, request.sa_title)
            sa_groups = get_sa_method_groups(G, request.sa_title)
            if not sa_nids:
                raise HTTPException(
                    status_code=404, detail=f"SA not found: {request.sa_title}"
                )
            decider = GroundTruthDecider(sa_nids, sa_groups)
        elif request.decider == "keyword":
            decider = KeywordDecider()
        elif request.decider == "llm":
            decider = LLMDecider()
        else:
            decider = AcceptAllDecider()

        # Determine groups
        if request.method_groups:
            selected_groups = request.method_groups
        elif request.sa_title:
            selected_groups = sorted(get_sa_method_groups(G, request.sa_title))
        else:
            all_groups = get_all_method_groups(G)
            selected_groups = decider.scope_method_groups(request.query, all_groups)

        # Expand
        engine = ExpansionEngine(G, store, decider)
        expansion = engine.run(request.query, selected_groups)

        # Compare
        service = SynthesisService(G, store)
        comparison = service.run_comparison(
            expansion,
            request.query,
            sa_title=request.sa_title,
            contextualize=request.contextualize,
        )

        return comparison.model_dump()

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Comparison failed")
        raise HTTPException(status_code=500, detail=str(e)) from e


# ---------------------------------------------------------------------------
# Singleton helpers
# ---------------------------------------------------------------------------

_content_store_cache = None


def _get_content_store():
    """Lazy singleton for ContentStore."""
    global _content_store_cache
    if _content_store_cache is None:
        from src.services.content_store import ContentStore

        _content_store_cache = ContentStore()
    return _content_store_cache
