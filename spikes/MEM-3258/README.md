# MEM-2120: ARC Data in Re.ai

Spike for ingesting ARC (Accenture Reinvention Console) data into Re.ai and proving it can be retrieved effectively across diverse user interactions.

ARC contains **147 production-ready solutions**, each with up to **20 content dimensions** (narratives, client stories, competitive positioning, ecosystem partnerships, sustainability, value metrics, and more), plus **~1,567 delivery assets** linked to solutions in many-to-many relationships. 50% of assets appear across multiple solutions with different descriptions each time (70-94% vary per solution).

## Design Documents

- **[Functional Specification](2026-04-07-arc-data-in-reai-design.md)** — Full engineering design
- **[Implementation Plan](2026-04-07-arc-data-implementation-plan.md)** — Task-by-task implementation plan

---

## Data Architecture

### Why Two Layers?

A comprehensive JSON per solution is ~140K tokens — far too large for LLM context. But the precise reference data (URLs, metadata, flags) is only ~4-5K tokens. This drives the separation:

| Layer | Contents | Purpose |
|-------|----------|---------|
| **Milvus Documents** (~2,950 .txt files) | Rich prose — the text the LLM reads to synthesise answers | Vector search needs natural language to match against user queries |
| **Companion JSONs** (147 solution files + asset catalog + indexes) | URLs, identifiers, categorisations — loaded after retrieval identifies the relevant entity | URLs must never be hallucinated; structured metadata enables precise rendering |

### Why 10 Document Types Per Solution?

Each type exists because different user intents need different content. A single large document per solution would produce chunks that mix unrelated topics, diluting embedding quality.

| Document | User intent it serves | Why it's separate |
|----------|----------------------|-------------------|
| Discovery | "What solutions for banking?" | Broad summary combining key signals — ensures the right solution surfaces for open-ended queries |
| Narrative | "Tell me about this solution" | Full value proposition — too detailed for discovery but needed for deep understanding |
| Business Context | "What problem does this solve?" | Executive-level challenges — distinct vocabulary from solution benefits |
| USP | "What differentiates us?" | Competitive positioning with specific claims (client counts, partnerships) |
| Components | "How is this implemented?" | Technology-specific terms (SAP S/4HANA, myConcerto) needed for technical queries |
| Ecosystem | "Who do we partner with?" | Partner details, analyst rankings — completely different content from solution narrative |
| Sustainability | "What's the ESG angle?" | Only 56% of solutions have this — separate so it doesn't dilute other docs |
| Value Metrics | "What outcomes does this deliver?" | Structured KPIs — distinct from narrative prose |
| Evidence | "What client stories?" | Proof points condensed from 130-192K char blobs via LLM at build time |
| Assets in Context | "What tools for this solution?" | Solution-specific asset positioning (descriptions vary per solution) |

**Plus ~1,560 deduplicated asset documents** for direct queries like "Tell me about GenWizard for SAP." Ingested once per unique asset to avoid skewing retrieval (Transformation GPS appears in 107 solutions — without deduplication it would dominate results).

### Deduplication Rules

Based on data analysis of which attributes are solution-specific vs asset-level:

| Deduplicated onto asset (100% consistent) | Stays with each solution (varies 70-94%) |
|--------------------------------------------|------------------------------------------|
| Category, sub-category, platform | Description, challenge, outcome |
| Industries, services, GenAI flag | Links (Stage 0, demo URLs) |
| Onboarding status, owner, POC | Featured status (59% vary by solution) |
| Benefits, use cases | Offering mappings (99.4% vary) |

---

## End-to-End Flow

Every user prompt passes through 8 steps. Each step has a specific purpose:

| Step | Component | Purpose | What happens |
|------|-----------|---------|-------------|
| **0** | `relevance_detector.py` | **Gate:** Prevent retrieval on off-topic queries | LLM classifies query as ARC-relevant or not. Competitors, general knowledge, corporate questions stopped here. Fails open on LLM errors. |
| **1** | `query_optimizer.py` | **Improve retrieval quality** | Strips conversational noise, expands vague terms, preserves entity names. Single focused query, natural language. |
| **2** | `retrieval_service.py` → EM API | **Find relevant content** | Query embedded via Cohere, searched in Milvus. Returns top-30 chunks with `source_id` (which entity) and `file_name` (which document type). |
| **3** | `selection_service.py` | **Identify entities** from chunks | Parses metadata. Groups chunks by solution/asset. Ranks by similarity. |
| **4** | `selection_service.py` | **Disambiguate** when candidates are close | LLM selects from top candidates. Skipped when there's a clear winner (>15% gap). |
| **5** | `selection_service.py` | **Load precise reference data** | Companion JSON for matched solution (deep links, KX docs, categorised assets with URLs). Asset catalog entry for asset queries. |
| **6** | `retrieval_service.py` | **Package for IH** | Bundles: text chunks (for LLM reasoning) + companion JSONs (for precision) + metadata (confidence, content types). |
| **7** | `demo_synthesis.py` | **Generate response** | LLM synthesises answer from chunks, cites URLs from companion data. In production, this is IH's responsibility. |

### Multi-Turn Conversations

Follow-up queries contain implicit references that must be resolved before entering the pipeline:

| Turn | User says | System must understand |
|------|-----------|----------------------|
| 1 | "What solutions for energy?" | Self-contained |
| 2 | "Tell me more about the SAP one" | "the SAP one" = Energy Enterprise Transformation on SAP Technologies |
| 3 | "What assets does it have?" | "it" = the solution from Turn 2 |
| 4 | "What about for utilities instead?" | Same question type, different solution |

`conversation_context.py` tracks previous turns and their results. Before each query enters Step 0, an LLM enrichment call resolves references using conversation history. The enriched query is self-contained and passes through Steps 0-7 normally.

### LLM Performance Note

The spike uses **Qwen3 Next 80B** locally via LiteLLM. LLM call latency depends on the local hardware. With a cloud-hosted model, the full pipeline would be faster. The spike validates approach and accuracy; production latency depends on model choice and hosting.

---

## Setup

### Prerequisites

- Python 3.11+
- Docker containers: `em_app`, `litellm-proxy`, `milvus-standalone`, `em_postgres`, `em_redis`, `em_kafka`, `em_kafka_consumer_1`
- Keycloak access for JWT tokens (5-minute expiry, auto-refreshed via `token_manager.py`)

### Install

```bash
cd spikes/MEM-2120
pip install -r requirements.txt
cp .env.example .env
# Edit .env with local values (EM_BASE_URL=http://localhost:8000, etc.)
```

### Infrastructure (One-Time)

1. **Add `arc` classification context** to EM's validator:
   - Edit `src/reinvention_ai_enterprise_memory/utils/validator.py`
   - Add `"arc"` to `VALID_CLASSIFICATION_CONTEXTS`
   - Restart `em_app` container

2. **Create tenant config:**
   ```sql
   docker exec em_postgres psql -U postgres -d enterprise_memory -c "
   INSERT INTO tenant_configs (
       tenant_id, classification_context, tenant_name, region,
       model_name, embedding_model_id, litellm_mode,
       litellm_api_key, litellm_proxy_url, litellm_team_id, litellm_team_key,
       embedding_batch_size, embedding_max_text_chars,
       embedding_request_connect_timeout, embedding_request_read_timeout,
       embedding_request_timeout_retries, litellm_llm_request_timeout,
       chunking_strategy, max_chunk_size, chunk_overlap,
       paragraphs_per_chunk, sentences_per_chunk, min_chunk_size,
       similarity_threshold, topic_modeling_strategy, n_topics, min_cluster_size,
       document_parser, vector_store_type, retrieval_method,
       retrieval_multiplication_factor, rerank_chunks, is_active
   ) VALUES (
       'em_arc', 'arc', 'ARC Data Spike', 'us-east-1',
       'qwen.qwen3-next-80b-a3b', 'cohere.embed-multilingual-v3', 'proxy',
       'litellm-master-key-2026', 'http://litellm:4000', 'emtenant1', 'sk-Af1nIePISSIx-KVbkFf4Jw',
       32, 20000, 10, 120, 2, 60,
       'meaningful', 1500, 100, 5, 10, 100,
       0.15, 'bertopic', 10, 5,
       'fitz', 'milvus', 'hybrid',
       1.5, false, true
   );"
   ```

---

## Pipeline

### 1. Generate Documents

```bash
python document_generator.py
```

Output: `output/solution_documents/` (~1,393 files) + `output/asset_documents/` (~1,560 files)

### 2. Generate Companion Data

```bash
python companion_data_generator.py
```

Output: `output/companions/` (147 JSONs) + `output/asset_catalog.json` + `output/indexes/`

### 3. Ingest into Enterprise Memory

```bash
# Test batch (50 solution + 10 asset files)
python token_manager.py --ingest-test

# Full ingestion (~2,950 files, ~15 min upload, ~12 hours Kafka processing)
python token_manager.py --ingest-all
```

Monitor: `docker logs em_kafka_consumer_1 2>&1 | grep -c "Completed:"`

### 4. Test Retrieval

```bash
python retrieval_service.py --query "What solutions for SAP transformation in energy?" --token <JWT>
```

### 5. Test Synthesis

```bash
python demo_synthesis.py --query "What solutions does Accenture have for energy SAP?" --token <JWT>
```

---

## Evaluation

### Purpose

Prove the system handles the full spectrum of real user interactions — including what it should NOT answer, and how it handles multi-turn conversations.

### Test Cases

**64 single-turn queries** across 7 categories:

| Category | Cases | What it tests |
|----------|-------|---------------|
| **Discover** | 12 | Finding solutions for a problem, industry, technology, or platform |
| **Understand** | 10 | Explaining a solution — value, differentiation, sustainability, ecosystem |
| **Decide** | 8 | Supporting proposals — proof points, differentiators, recommended assets |
| **Execute** | 8 | Guiding delivery — phase-by-phase assets, tool details, deployment readiness |
| **Cross-Entity** | 6 | Spanning solutions — asset reuse, industry comparison, platform queries |
| **Negative** | 12 | Correctly rejecting off-topic queries — competitors, general knowledge, corporate data |
| **Edge** | 8 | Handling poor input — single words, typos, non-English, multi-question prompts |

**5 multi-turn scenarios** (16 total turns):

| Scenario | Turns | What it tests |
|----------|-------|---------------|
| **Solution Deep Dive** | 4 | Discovery → pronoun ("the SAP one") → "it" → "here" |
| **Pivot to New Topic** | 3 | Solution → implicit follow-up → pivot with same question type |
| **Asset Exploration** | 3 | Direct asset → "which solutions use this?" → new asset |
| **Proposal Building** | 4 | Proposal → "differentiators?" → "client stories?" → "assets?" (all implicit) |
| **Topic Leaves ARC** | 2 | ARC-relevant → off-topic (should detect and reject) |

### Metrics

**9 dimensions, each answering a specific question:**

| Metric | Question it answers |
|--------|---------------------|
| **Retrieval Accuracy** | Is the expected entity in the top-5 results? (per category) |
| **Content Type Relevance** | When we expect evidence docs, do evidence docs appear? |
| **Confidence Calibration** | Can we distinguish good matches from poor ones by score? (separation gap) |
| **Negative Rejection** | Does Step 0 correctly stop off-topic queries before retrieval? |
| **Query Optimization Impact** | Does rewriting the query actually improve results? (per-query comparison) |
| **Companion Data Integrity** | Does the companion JSON load with deep link, assets, KX docs? |
| **Synthesis Quality** | Does the response contain source URLs? Acknowledge uncertainty for low confidence? |
| **Latency** | Per-step timing with min/avg/max/p95 |
| **Multi-Turn Accuracy** | Does enrichment resolve pronouns correctly? Does retrieval find the right entity after enrichment? |

### Running

```bash
# Full evaluation (~45 min)
python eval_comprehensive.py

# Without synthesis (~15 min)
python eval_comprehensive.py --skip-synthesis

# Single-turn only (~10 min)
python eval_comprehensive.py --skip-synthesis --skip-multi-turn

# Multi-turn only (~5 min)
python eval_comprehensive.py --multi-turn-only

# Single category
python eval_comprehensive.py --category negative --skip-synthesis --skip-multi-turn
```

Output: `output/eval_comprehensive_report.md` + `output/eval_comprehensive_report.json`

---

## Key Design Decisions

### Query Optimizer: Simpler is Better

Three versions tested. The simple rewrite (strip noise, expand terms, single query) outperformed the data-informed version that injected document-type vocabulary:

| Version | Hit Rate | Separation Gap | Why |
|---------|----------|---------------|-----|
| v1 (3 boolean sub-queries) | 81% | 2.0% | Boolean syntax doesn't help semantic search; 3x retrieval cost |
| **v2 (simple rewrite)** | **83%** | **4.7%** | Clean natural language lets the embedding model do its job |
| v3 (data-informed vocabulary) | 73% | 4.4% | Injecting document terms diluted the semantic signal |

### Relevance Detection: LLM Gate Before Retrieval

Without it: 0% negative rejection — even off-topic queries match something at 60%+ similarity (inherent to dense embeddings). With the LLM classifier at Step 0: 92% of off-topic queries correctly rejected before retrieval runs.

### Source ID Constraints

EM's `source_id` validation blocks double hyphens (`--`, SQL comment syntax) and SQL keywords (`UPDATE`, `DELETE`) at word boundaries. The ingestor uses `_safe_source_id()` which:
- Replaces hyphens around SQL keywords with underscores
- Truncates names >100 chars with an 8-char SHA256 hash suffix
- Uses dot separator for asset prefix (`asset.genwizard-for-sap`)

The companion data generator stores both `slug` (original) and `em_slug` (EM-safe) so the selection service can look up assets by what EM actually returns.

---

## File Reference

| File | Step | Purpose |
|------|------|---------|
| `config.py` | — | Centralised configuration (env vars, paths, char limits) |
| `html_utils.py` | — | HTML processing, mojibake fixing, KX link extraction |
| `slugify.py` | — | URL-friendly slug generation |
| `data_loader.py` | — | Load all source CSVs/Excel into memory |
| `document_generator.py` | — | Generate solution + asset document files for Milvus |
| `companion_data_generator.py` | — | Generate companion JSONs + cross-entity indexes |
| `llm_client.py` | — | Shared LLM HTTP client (LiteLLM proxy) |
| `em_ingestor.py` | — | Ingest documents into EM API |
| `relevance_detector.py` | Step 0 | LLM-based ARC relevance classification |
| `query_optimizer.py` | Step 1 | LLM-based query reformulation |
| `selection_service.py` | Steps 3-5 | Entity identification, LLM selection, companion loading |
| `retrieval_service.py` | Steps 0-6 | End-to-end retrieval orchestration |
| `conversation_context.py` | Pre-Step 0 | Multi-turn conversation state + query enrichment |
| `eval_retrieval.py` | — | Quick evaluation (13 cases) |
| `eval_comprehensive.py` | — | Comprehensive evaluation (64 single-turn + 16 multi-turn, 9 metrics) |
| `demo_synthesis.py` | Step 7 | IH synthesis simulation |
| `token_manager.py` | — | Keycloak token auto-refresh + ingestion runner (**not version-controlled**) |
