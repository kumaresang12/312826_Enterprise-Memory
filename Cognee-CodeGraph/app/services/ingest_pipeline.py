"""Orchestrate a full repo -> cognee-graph ingestion.

Flow:

1. Clone or open the repo (``repo_loader.clone_or_open``).
2. Walk source files filtered by language + path + size.
3. For each file, dispatch to the right ``LanguageAdapter`` to get a
   ``ParsedFile``. Parsing runs in a thread executor — tree-sitter
   is CPU-bound and not async-friendly.
4. Two-pass symbol resolution (:func:`symbol_table.build_graph`)
   produces DataPoints + typed custom edges.
5. ``cognee.tasks.storage.add_data_points`` writes the lot into the
   graph + vector stores.
6. ``cognee.tasks.summarization.summarize_code`` adds ``CodeSummary``
   nodes so the natural-language target-resolution path
   (``CodeSummary_text`` vector search) works.
7. Job state updated end-of-run.

We hold :data:`CODEGRAPH_LOCK` for the whole SDK section. Mutating
cognee's global ContextVar (``set_database_global_context_variables``)
and the lru-cached engine factories isn't safe to interleave; the
lock keeps a second ingest blocked until the first one finishes.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from typing import List

from app.config import settings
from app.dependencies import (
    CODEGRAPH_LOCK,
    JOBS,
    JOBS_LOCK,
    JobState,
    get_service_account_user,
)
from app.models.requests import IngestRequest
from app.services import language_adapters as la
from app.services import repo_loader, symbol_table

logger = logging.getLogger(__name__)


# Concurrency cap for the parse phase. Parsing is CPU-bound and tree-
# sitter holds the GIL, so adding more threads past a small handful
# is wasted RAM and hurts overall throughput.
_PARSE_CONCURRENCY = 4


# ── Public entrypoints ────────────────────────────────────────────


def create_job(req: IngestRequest) -> JobState:
    """Allocate a JobState + register it in :data:`JOBS`.

    Done synchronously so the router's response includes the
    ``job_id`` even before the background task starts running.
    """
    job_id = uuid.uuid4().hex
    state = JobState(
        job_id=job_id,
        dataset_name=req.dataset_name,
        status="queued",
        languages=list(req.languages or settings.default_languages),
    )
    JOBS[job_id] = state
    return state


async def run_job(job_id: str, req: IngestRequest) -> None:
    """Background task body. Updates the JobState as work progresses."""
    state = JOBS.get(job_id)
    if state is None:
        logger.error("[INGEST] job_id=%s vanished from registry", job_id)
        return

    state.status = "running"
    state.started_at = time.time()
    state.message = "Cloning / opening repo…"

    repo = None
    try:
        # ``SecretStr`` -> str only at the boundary so the cleartext
        # token never sits on the JobState or in logging fields.
        token = (
            req.github_token.get_secret_value() if req.github_token else None
        )
        repo = await asyncio.to_thread(
            repo_loader.clone_or_open,
            req.github_url,
            req.local_path,
            req.branch,
            token,
        )
        state.message = "Parsing source files…"

        languages = list(req.languages or settings.default_languages)
        file_entries = await asyncio.to_thread(
            _collect_file_entries, repo, languages, req.paths, req.excludes
        )
        parsed = await _parse_file_entries(file_entries)
        state.files_seen = repo.files_seen
        state.files_parsed = len(parsed)
        state.skipped = list(repo.skipped)

        if not parsed:
            state.status = "failed"
            state.message = (
                "No source files matched the language allow-list. "
                "Check `languages` and `paths`."
            )
            state.finished_at = time.time()
            return

        state.message = "Building graph (symbol resolution)…"
        build = symbol_table.build_graph(
            repo_name=req.dataset_name,
            repo_url=req.github_url,
            parsed_files=parsed,
        )
        state.functions = build.counts_functions
        state.classes = build.counts_classes
        state.tests = build.counts_tests
        state.routes = build.counts_routes
        state.config_keys = build.counts_config_keys
        state.edges_calls = build.counts_calls_resolved
        state.edges_imports = build.counts_imports_resolved
        state.edges_inherits = build.counts_inherits_resolved
        state.edges_reads_config = build.counts_reads_config

        # Final symbol-count guard. Past this point cognee is going
        # to embed every node; refuse politely if the operator handed
        # us a monorepo.
        if len(build.nodes) > settings.max_symbols:
            state.status = "failed"
            state.message = (
                f"Aborted: repo produced {len(build.nodes)} graph "
                f"nodes which exceeds CODEGRAPH_MAX_SYMBOLS "
                f"({settings.max_symbols}). Use `paths` to scope the "
                f"ingest to a subdirectory, or raise the cap."
            )
            state.finished_at = time.time()
            return

        state.message = "Writing nodes + edges to cognee…"
        await _write_to_cognee(req.dataset_name, build, state)

        # Optional Phase A: layer cognee's semantic graph on top.
        # We pass the same file list to ``cognee.add()`` (so cognee
        # registers the source content as data items) and then run
        # ``cognify()`` against the same dataset. The two graphs live
        # side-by-side: ours wins on structure (calls/imports/inherits)
        # and cognee's wins on free-text concepts (Entity / EntityType
        # / TextSummary).
        if req.run_cognify:
            state.message = "Running cognee.add + cognee.cognify…"
            await _run_cognify_layer(
                dataset_name=req.dataset_name,
                repo_root=repo.root,
                file_entries=file_entries,
                state=state,
            )
        else:
            state.cognify_status = "skipped"
            state.cognify_message = (
                "run_cognify=False — skipped Phase A semantic enrichment. "
                "Pass run_cognify=true to layer cognee's Entity / "
                "TextSummary graph on top of the structural ingest."
            )

        state.status = "success"
        state.message = (
            f"Ingested {state.files_parsed} files, {state.functions} "
            f"functions, {state.classes} classes, {state.tests} tests, "
            f"{state.routes} routes, {state.config_keys} config keys — "
            f"graph ready. cognify={state.cognify_status}."
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("[INGEST] job_id=%s failed", job_id)
        state.status = "failed"
        state.error = f"{exc.__class__.__name__}: {exc}"
        state.message = state.error
    finally:
        if repo is not None:
            try:
                repo_loader.cleanup_clone(repo)
            except Exception:  # noqa: BLE001
                logger.exception("[INGEST] cleanup_clone raised")
        state.finished_at = time.time()


# ── Internals ──────────────────────────────────────────────────────


def _collect_file_entries(
    repo: repo_loader.LoadedRepo,
    languages: List[str],
    paths: List[str] | None,
    excludes: List[str] | None,
) -> list[repo_loader.FileEntry]:
    """Synchronous walk — does disk I/O on a worker thread."""
    return list(
        repo_loader.walk_source_files(repo, languages, paths, excludes)
    )


async def _parse_file_entries(file_entries: list[repo_loader.FileEntry]):
    """Fan parsing out across a thread pool.

    Split out from the file walk so the cognify layer can use the
    file paths without re-walking the repo. Parsing keeps the same
    ``_PARSE_CONCURRENCY`` cap as before.
    """
    if not file_entries:
        return []

    sem = asyncio.Semaphore(_PARSE_CONCURRENCY)

    async def _parse_one(entry: repo_loader.FileEntry):
        adapter = la.get_adapter(entry.extension)
        if adapter is None:
            return None
        async with sem:
            try:
                return await asyncio.to_thread(
                    adapter.parse, entry.relative_path, entry.source
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "[PARSE] adapter %s blew up on %s: %s",
                    adapter.language_name,
                    entry.relative_path,
                    exc,
                )
                return None

    results = await asyncio.gather(*(_parse_one(e) for e in file_entries))
    return [r for r in results if r is not None and (r.functions or r.classes)]


async def _write_to_cognee(
    dataset_name: str,
    build: symbol_table.GraphBuild,
    state: JobState,
):
    """Persist nodes + custom edges + summaries inside the SDK lock.

    Writes are **chunked** in two ordered phases so the underlying
    Ladybug (Kuzu-fork) storage engine never sees a single transaction
    big enough to trip its ``csr_node_group.cpp:UNREACHABLE_CODE``
    assertion. Empirically that assertion fires once a single
    ``add_data_points`` call asks Ladybug to rebuild the CSR
    adjacency list for more than ~1k nodes-and-edges at once on a
    real-codebase-sized graph; the safe default is 500 per batch.

    Phase 1 — nodes only (one chunk per ``write_batch_size`` nodes).
    Phase 2 — custom edges only. Phase 1 finishes before phase 2 so
    every edge target node is guaranteed to exist when the edge is
    written, no matter which chunk it landed in.

    ``state.message`` is updated between batches so the UI's
    ``/jobs/{id}`` polling shows real per-batch progress instead of
    a multi-minute opaque "writing…" wait.
    """
    try:
        from cognee.context_global_variables import (
            set_database_global_context_variables,
        )
        from cognee.modules.data.methods import (
            create_authorized_dataset,
            get_authorized_dataset_by_name,
        )
        from cognee.tasks.storage.add_data_points import add_data_points
        from cognee.tasks.summarization.summarize_code import summarize_code
    except ImportError as exc:
        raise RuntimeError(
            "Could not import the cognee SDK. Activate the cognee venv "
            "and reinstall cognee. "
            f"Underlying error: {exc}"
        ) from exc

    user = await get_service_account_user()

    async with CODEGRAPH_LOCK:
        dataset = await get_authorized_dataset_by_name(
            dataset_name, user, "write"
        )
        if dataset is None:
            logger.info(
                "[INGEST] Creating new dataset %s for user %s",
                dataset_name,
                user.id,
            )
            dataset = await create_authorized_dataset(dataset_name, user)
        else:
            logger.info(
                "[INGEST] Re-using existing dataset %s (id=%s) — "
                "ingest will append into the same graph",
                dataset_name,
                dataset.id,
            )

        async with set_database_global_context_variables(dataset.id, user.id):
            batch_size = max(1, settings.write_batch_size)
            node_total = len(build.nodes)
            edge_total = len(build.custom_edges)
            node_chunks = max(1, (node_total + batch_size - 1) // batch_size) if node_total else 0
            edge_chunks = max(1, (edge_total + batch_size - 1) // batch_size) if edge_total else 0
            logger.info(
                "[INGEST] chunked write: nodes=%d (%d batches) "
                "custom_edges=%d (%d batches) batch_size=%d",
                node_total, node_chunks,
                edge_total, edge_chunks,
                batch_size,
            )

            # ── Phase 1: write all nodes in batches ────────────────
            # Custom edges are explicitly NOT included here so Ladybug
            # never sees an edge referencing a node from a later batch.
            for offset in range(0, node_total, batch_size):
                chunk = build.nodes[offset:offset + batch_size]
                idx = (offset // batch_size) + 1
                progress_msg = (
                    f"Writing nodes batch {idx}/{node_chunks} "
                    f"({offset + len(chunk)}/{node_total})…"
                )
                state.message = progress_msg
                logger.info("[INGEST] %s", progress_msg)
                await add_data_points(
                    data_points=chunk,
                    custom_edges=None,
                )

            # ── Phase 2: write all custom edges in batches ─────────
            # Phase 1 finished, so every (source, target) referenced
            # below is already in Ladybug's node table.
            for offset in range(0, edge_total, batch_size):
                chunk = build.custom_edges[offset:offset + batch_size]
                idx = (offset // batch_size) + 1
                progress_msg = (
                    f"Writing edges batch {idx}/{edge_chunks} "
                    f"({offset + len(chunk)}/{edge_total})…"
                )
                state.message = progress_msg
                logger.info("[INGEST] %s", progress_msg)
                try:
                    await add_data_points(
                        data_points=[],
                        custom_edges=chunk,
                    )
                except Exception as exc:  # noqa: BLE001
                    # If Ladybug still chokes on a specific edge after
                    # the symbol-table prune pass, surface the batch
                    # bounds + a sample of edge triples so the operator
                    # can pinpoint the offender in the logs. The
                    # exception is re-raised unchanged so the job
                    # still fails with the same RuntimeError, but with
                    # ``[INGEST/EDGE-DUMP]`` context just above it.
                    sample = chunk[:3] + (chunk[-3:] if len(chunk) > 3 else [])
                    sample_repr = "; ".join(
                        f"({str(s)[:8]}..->{str(t)[:8]}.. rel={r})"
                        for s, t, r, _ in sample
                    )
                    logger.error(
                        "[INGEST/EDGE-DUMP] batch %d/%d (offset %d..%d) "
                        "of %d edges failed with %s -- sample: %s",
                        idx, edge_chunks,
                        offset, offset + len(chunk),
                        edge_total,
                        exc.__class__.__name__,
                        sample_repr,
                    )
                    raise

            # Summarisation populates the CodeSummary vector index
            # cognee uses for natural-language target resolution.
            # ``summarize_code`` is an async generator — it yields
            # the original nodes back interspersed with CodeSummary
            # instances. We collect just the summaries and store them.
            #
            # CRITICAL FILTER: cognee's ``summarize_code`` picks up
            # ANY DataPoint with a ``source_code`` attribute (which
            # includes our FunctionDefinition / ClassDefinition /
            # ImportStatement / TestSymbol etc.), but then constructs
            # ``CodeSummary(summarizes=<node>)`` where ``summarizes``
            # is strictly typed as ``Union[CodeFile, CodePart]``.
            # Passing anything else trips a Pydantic validation error
            # and the WHOLE generator bails after one bad node — so we
            # end up with zero summaries. Filter to CodeFile only on
            # our side; the file-level summary is what the
            # description-based target resolver actually uses.
            try:
                from cognee.shared.CodeGraphEntities import (
                    CodeFile,
                    CodePart,
                )
                _SUMMARIZABLE = (CodeFile, CodePart)
            except ImportError:
                _SUMMARIZABLE = ()  # type: ignore[assignment]

            summarizable_nodes = [
                n for n in build.nodes if isinstance(n, _SUMMARIZABLE)
            ]
            logger.info(
                "[INGEST] summarize_code: %d/%d nodes are CodeFile/CodePart",
                len(summarizable_nodes),
                len(build.nodes),
            )

            summaries = []
            try:
                from cognee.tasks.summarization.models import (
                    CodeSummary,
                )
            except ImportError:
                CodeSummary = None  # type: ignore

            try:
                async for item in summarize_code(summarizable_nodes):
                    if CodeSummary is not None and isinstance(item, CodeSummary):
                        summaries.append(item)
            except Exception as exc:  # noqa: BLE001
                # Summarisation failures are non-fatal — the graph is
                # still useful for exact file/symbol lookups even
                # without natural-language target resolution.
                logger.warning(
                    "[INGEST] summarize_code raised %s; continuing "
                    "without CodeSummary nodes.",
                    exc,
                )

            if summaries:
                sum_total = len(summaries)
                sum_chunks = max(
                    1, (sum_total + batch_size - 1) // batch_size
                )
                logger.info(
                    "[INGEST] Persisting %d CodeSummary node(s) "
                    "in %d batch(es)…",
                    sum_total,
                    sum_chunks,
                )
                for offset in range(0, sum_total, batch_size):
                    chunk = summaries[offset:offset + batch_size]
                    idx = (offset // batch_size) + 1
                    progress_msg = (
                        f"Writing summaries batch {idx}/{sum_chunks} "
                        f"({offset + len(chunk)}/{sum_total})…"
                    )
                    state.message = progress_msg
                    logger.info("[INGEST] %s", progress_msg)
                    await add_data_points(data_points=chunk)


async def _run_cognify_layer(
    *,
    dataset_name: str,
    repo_root,
    file_entries: list[repo_loader.FileEntry],
    state: JobState,
) -> None:
    """Run cognee.add + cognee.cognify against the same dataset.

    The semantic layer is OPTIONAL — operators opt in via
    ``IngestRequest.run_cognify``. The architecture rationale:

    * Our tree-sitter pass owns the *structural* graph (precise
      file/class/function/calls/imports/inherits — never wrong, never
      hallucinated).
    * ``cognee.cognify()`` owns the *semantic* graph (Entity /
      EntityType / TextSummary extracted from raw source text). Good
      at "all symbols about authentication" / "where do we encrypt
      passwords"; bad at "exact call graph".

    Both layers persist into the same Cognee dataset, so impact
    queries traverse the union of edges. The two are not
    coordinated at write-time — they're independent perspectives on
    the same code. That's the architect's point about "use Cognee
    for memory/reasoning AND static analysis for exact code
    dependencies", made operational.

    Failures in this step are NON-fatal: the structural graph is
    already in place, so impact analysis still works without the
    Entity layer. We capture the failure into ``state.cognify_*`` so
    the job report shows what happened.
    """
    try:
        import cognee  # type: ignore
    except ImportError as exc:
        state.cognify_status = "failed"
        state.cognify_message = (
            f"cognee not importable for cognify step: {exc}"
        )
        logger.warning("[COGNIFY] skipped: %s", state.cognify_message)
        return

    if not file_entries:
        state.cognify_status = "skipped"
        state.cognify_message = (
            "No file entries available for cognify step."
        )
        return

    # Build the list of absolute file paths to hand to cognee.add.
    # We use ``file://`` URIs so the cognee Loader picks the local
    # filesystem reader unambiguously regardless of working directory.
    file_uris: list[str] = []
    for entry in file_entries:
        abs_path = (repo_root / entry.relative_path).resolve()
        # ``Path.as_uri()`` handles Windows drive letters correctly.
        try:
            file_uris.append(abs_path.as_uri())
        except ValueError:
            # Some pathlib versions reject paths with spaces — fall
            # back to a raw absolute path which cognee also accepts.
            file_uris.append(str(abs_path))

    user = await get_service_account_user()

    state.cognify_status = "running"
    state.cognify_message = (
        f"cognee.add: {len(file_uris)} files, then cognee.cognify…"
    )

    async with CODEGRAPH_LOCK:
        # ``cognee.add(list_of_uris, ...)`` internally fans out one
        # ``add_pipeline`` task per URI with asyncio concurrency.
        # That used to corrupt our SQLite-backed upstream because
        # multiple aiosqlite writers raced for the single write lock
        # and intermittently failed with
        # ``OperationalError: database is locked``. We worked around
        # this by feeding cognee.add ONE URI at a time, but that made
        # a 500-file ingest serial and painfully slow.
        #
        # The upstream relational store is now PostgreSQL (see
        # ``C:\\Projects\\Reinv.AI\\cognee\\.env`` ``DB_PROVIDER=postgres``),
        # so concurrent writers are first-class and bulk-add is safe
        # again. We pass the full list back to cognee.add and let it
        # parallelise. ``CODEGRAPH_LOCK`` still serialises ACROSS
        # jobs so two different ingest jobs cannot trample each
        # other's global cognee context variables.
        try:
            logger.info(
                "[COGNIFY] cognee.add dataset=%s files=%d (bulk; "
                "upstream relational store is Postgres so intra-add "
                "concurrency is safe)",
                dataset_name,
                len(file_uris),
            )
            await cognee.add(
                file_uris,
                dataset_name=dataset_name,
                user=user,
            )
            logger.info(
                "[COGNIFY] cognee.cognify dataset=%s",
                dataset_name,
            )
            state.cognify_message = (
                f"cognee.cognify dataset={dataset_name}…"
            )
            await cognee.cognify(
                datasets=[dataset_name],
                user=user,
            )
        except Exception as exc:  # noqa: BLE001
            state.cognify_status = "failed"
            state.cognify_message = (
                f"{exc.__class__.__name__}: {exc} — structural "
                f"graph is intact; semantic layer skipped."
            )
            logger.warning(
                "[COGNIFY] cognee.add/cognify failed: %s",
                state.cognify_message,
            )
            return

    state.cognify_status = "success"
    state.cognify_message = (
        f"cognee.add + cognify completed for {len(file_uris)} files."
    )
