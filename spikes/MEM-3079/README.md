# MEM Spike - Raw vs Structured Query Strategy

This spike answers:

1. Does querying with raw user statement produce better chunks than querying with structured `{domain, journey_type, intent}`?
2. How many tokens are consumed to form the context frame for each strategy?
3. What are the recommended query strategy, `top_k`, and `relevance_threshold` per domain?

The implementation uses:

- **Milvus** for vector retrieval
- **Neo4j** for structured graph filtering
- **LiteLLM** for embedding generation
- **Embedding model**: `cohere.embed-multilingual-v3`
- **Docker Compose** to run all required services **and** the Python evaluator
- **Markdown output** for the final retrieval quality report

Milvus uses **two collections**:

- `MILVUS_RAW_COLLECTION`: used by raw user-statement retrieval flow
- `MILVUS_GRAPH_COLLECTION`: used by graph-assisted retrieval flow

This keeps both strategies isolated and allows schema changes per strategy without coupling.

## Folder Contents

```
MEM/
├── docker-compose.yml
├── Dockerfile
├── Dockerfile.runner
├── litellm.yaml
├── ui_app.py
├── .env.example
├── requirements.txt
├── run_spike.py
├── run_spike_milvus.py
├── data/
│   ├── corpus.json
│   └── evaluation_queries.json
└── output/
    ├── retrieval_quality_report.md   # generated
    └── grid_metrics.json             # generated
```

## 1) Run Entire Spike via Docker Compose

From this folder:

```powershell
docker compose up --build --abort-on-container-exit mem-spike-runner
```

This command will:

- build the Python runner image
- start LiteLLM, Milvus, and Neo4j dependencies
- run `run_spike.py` inside `mem-spike-runner`
- stop once the runner exits

If you use Podman Compose, the default `Dockerfile` is used for image build compatibility.

Optional status check:

```powershell
docker compose ps
```

Generated files on host:

- `output/retrieval_quality_report.md`
- `output/query_embedding_token_report.md` (alias with same quality+token content)
- `output/grid_metrics.json`
- `output/query_embedding_token_metrics.json` (alias for UI compatibility)

## 2) Configure LiteLLM Credentials

Copy environment template and set AWS credentials for Bedrock:

```powershell
copy .env.example .env
```

Required values in `.env`:

- `LITELLM_EMBEDDING_MODEL=cohere.embed-multilingual-v3`
- `AWS_REGION` (for example `us-east-1`)
- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`

`LITELLM_PROXY_URL` is prewired to the local compose LiteLLM service.

## 3) Re-run Without Re-ingestion

```powershell
docker compose run --rm mem-spike-runner python run_spike.py --skip-bootstrap
```

## 3.1) Run UI for Ingestion + Retrieval

Start the web UI:

```powershell
docker compose up --build mem-spike-ui
```

Open browser:

- `http://localhost:8501`

UI capabilities:

- Upload file and ingest with method `raw` or `graph`
- For graph ingestion, capture `domain`, `journey_type`, and `intent`
- Retrieve chunks with method `raw` or `graph`
- For graph retrieval, filter candidates via Neo4j metadata
- Show context-frame token metrics in retrieval (`query`, `context`, `total`)
- Optional retrieval quality metrics in UI when expected `chunk_id`s are provided (`precision`, `recall`, `MRR`)
- Dedicated report tab showing per-domain recommended `strategy`, `top_k`, and `relevance_threshold`

## 3.2) Run Milvus Graph RAG Script

This is the notebook-style Milvus Graph RAG flow implemented as a Python script (`run_spike_milvus.py`), using LiteLLM for embeddings (and optional chat completion).

Run with compose:

```powershell
docker compose up --build --abort-on-container-exit mem-spike-milvus-graph-rag
```

Optional env:

- `LITELLM_CHAT_MODEL` (default in compose: `bedrock-claude`)
- `GRAPH_RAG_QUERY`
- `GRAPH_RAG_QUERY_NER`
- `GRAPH_RAG_TOP_K`
- `GRAPH_RAG_TARGET_DEGREE`

## 3.3) Build Healthcare + Finance Data from PDF

Generate chunked corpus and evaluation query files with unique `chunk_id` values for both domains.

Use Docker Compose for this flow.

1. Start dependencies:

```powershell
docker compose up -d litellm-postgres litellm etcd minio milvus neo4j
```

2. Place your source PDF at `data/source.pdf` (inside this MEM-3079 folder).

3. Run data generation service:

```powershell
docker compose run --rm mem-spike-data-builder
```

Generated files:

- `data/healthcare_corpus.json`
- `data/healthcare_evaluation_queries.json`
- `data/finance_corpus.json`
- `data/finance_evaluation_queries.json`
- `data/corpus_healthcare_finance.json`
- `data/evaluation_queries_healthcare_finance.json`

Each query includes `expected_chunk_id` and `relevant_chunk_ids` so retrieval can be scored directly against chunk IDs.

## 3.4) Evaluate Chunk-ID Accuracy (Graph vs Non-Graph)

This evaluation uses binary scoring per query:

- `1` if retrieved top chunk ID == `expected_chunk_id`
- `0` otherwise

Run evaluation with Docker Compose:

```powershell
docker compose run --rm mem-spike-accuracy-eval
```

Outputs:

- `output/chunk_id_accuracy_metrics.json`
- `output/chunk_id_accuracy_report.md`
- `output/final_retrieval_evaluation_report.md`
- `output/METRICS_README.md`

The report compares:

- Non-graph top-1 accuracy
- Graph top-1 accuracy
- Non-graph hit@k
- Graph hit@k

Both services use the same running compose network and containers.

## 3.5) One-Command Docker Compose Pipeline (Recommended)

If you want everything through Docker Compose only (no separate script runs), use:

```powershell
docker compose up --abort-on-container-exit mem-spike-full-pipeline
```

This single service will:

- Generate healthcare + finance data from the mounted PDF
- Run graph vs non-graph chunk_id accuracy evaluation
- Write final outputs to `output/`

Expected output files:

- `output/chunk_id_accuracy_metrics.json`
- `output/chunk_id_accuracy_report.md`
- `output/final_retrieval_evaluation_report.md`
- `output/METRICS_README.md`

## 4) Override Tuning Knobs (Optional)

You can override candidate settings from compose run:

```powershell
docker compose run --rm -e TOP_K_CANDIDATES=3,5,10 -e RELEVANCE_THRESHOLDS=0.1,0.2,0.3 mem-spike-runner
```

## 5) Stop and Clean Up

```powershell
docker compose down
```

## Strategy Definitions

- `raw`: Uses the full user statement as embedding query in Milvus.
- `structured`: Uses Neo4j to filter candidates by exact `(domain, journey_type, intent)`, then performs Milvus similarity search over that candidate set.

## How We Compare Raw vs Graph-Assisted Retrieval

For each evaluation query, we run **both** paths and compare quality + token cost.

### A) Raw path (Milvus only)

1. Use `user_statement` directly as the embedding query.
2. Search `MILVUS_RAW_COLLECTION` with selected `top_k`.
3. Apply `relevance_threshold` to keep only sufficiently relevant hits.
4. Compute metrics: Precision, Recall, F1, MRR, and context tokens.

### B) Graph-assisted path (Neo4j + Milvus)

1. Use `(domain, journey_type, intent)` to query Neo4j and get candidate `chunk_id`s.
2. Build a structured embedding query text: `"{intent} {journey_type} {domain}"`.
3. Search `MILVUS_GRAPH_COLLECTION` with the same `top_k`, but constrained to Neo4j candidate chunk IDs.
4. Apply the same `relevance_threshold`.
5. Compute the same metrics for fair comparison.

### Example

Given query:

- `user_statement`: "How can I reset my password if my MFA device is unavailable?"
- `domain`: `it`
- `journey_type`: `password_reset`
- `intent`: `self_service_reset`

Raw path behavior:

- Embeds the full sentence and searches all chunks in Milvus.

Graph-assisted path behavior:

- Neo4j first narrows candidates to chunks linked to `it -> password_reset -> self_service_reset`.
- Milvus then ranks only those candidates semantically.

Comparison interpretation:

- If graph-assisted improves F1/MRR and lowers context tokens, structured strategy is better for that domain.
- If raw retrieves better relevant chunks despite broader search, raw strategy is better for that domain.

The final report selects recommendations per domain by score:

- `score = F1 + 0.25 * MRR - 0.0005 * avg_context_tokens`

## Embedding Notes

- Embeddings are generated through LiteLLM endpoint `/v1/embeddings`.
- The runner is configured to use `cohere.embed-multilingual-v3`.

## Token Analysis Scope

Token usage is measured as:

- query tokens (`raw` user statement OR structured query text)
- plus context tokens from retrieved chunks above `relevance_threshold`

Total context-frame token cost per query:

`total_tokens = query_tokens + context_tokens`

## Tuning Knobs

Configure in `.env`:

- `TOP_K_CANDIDATES` (example: `3,5,8`)
- `RELEVANCE_THRESHOLDS` (example: `0.15,0.25,0.35`)
- `MILVUS_RAW_COLLECTION` (example: `mem_query_strategy_eval_raw`)
- `MILVUS_GRAPH_COLLECTION` (example: `mem_query_strategy_eval_graph`)

## Expected Output

The markdown report includes:

- recommended global query strategy
- domain-level recommended `top_k`
- domain-level recommended `relevance_threshold`
- quality metrics (`precision`, `recall`, `F1`, `MRR`)
- token efficiency metrics for context frame construction
