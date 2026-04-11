# Pipeline Technical Document

## 1. Executive Summary

The spike implements a 10-step retrieval pipeline with two data layers:

* Milvus prose documents for semantic vector search
* Companion JSON files for precision data (URLs, contacts, metadata)

Every positive query passes through 4 LLM calls:

1. relevance classification,
2. query optimization,
3. entity/section selection,
4. synthesis

The pipeline proves that 147 Accenture solutions and ~1,560 delivery assets can be ingested into Enterprise Memory and retrieved effectively for diverse user interactions including discovery, proposal preparation, delivery planning, and multi-turn conversations.

## 2. Data Architecture

### Two-Layer Separation

The system separates ARC data into two layers:

**Layer 1 — Documents in Milvus (~2,953 .txt files):** Natural language prose ingested into Enterprise Memory for vector search. These are what the LLM reasons over to synthesize responses. Organized as multiple focused documents per solution plus one deduplicated document per unique asset.

**Layer 2 — Companion JSON Files (~1,709 files):** Structured data loaded after retrieval for precision. 147 solution companion JSONs at `output/companions/{slug}.json` and ~1,560 individual asset JSON files at `output/assets/{slug}.json`. These contain URLs, contacts, metadata, client stories, and links that must never be hallucinated.

### 10 Document Types Per Solution

Each solution generates up to 10 document files (fewer where satellite data doesn't exist). All share `source_id` = solution slug. File naming pattern: `{slug}--{type}.txt`.

| Document Type | File Pattern | Purpose | Typical Size |
|---------------|-------------|---------|-------------|
| `discovery` | `{slug}--discovery.txt` | Broad discovery — match problems, industries, technologies | 3-5K chars |
| `narrative` | `{slug}--narrative.txt` | Detailed understanding — value propositions, benefits | 4-28K chars |
| `business-context` | `{slug}--business-context.txt` | Executive challenge and problem framing | 4-12K chars |
| `usp` | `{slug}--usp.txt` | Competitive differentiation and positioning | 9-23K chars |
| `components` | `{slug}--components.txt` | Implementation approach and technology details | Up to 20K chars |
| `ecosystem` | `{slug}--ecosystem.txt` | Partnership and alliance queries | 10-15K chars |
| `sustainability` | `{slug}--sustainability.txt` | ESG and sustainability positioning | 10-15K chars |
| `value-metrics` | `{slug}--value-metrics.txt` | Measurable outcomes, KPIs, ROI data | 0.5-5K chars |
| `evidence` | `{slug}--evidence.txt` | Client stories, proof points, thought leadership | 5-10K chars |
| `assets-in-context` | `{slug}--assets-in-context.txt` | Solution-specific asset queries and delivery tools | 5-20K chars |

### Per-Asset Documents

Deduplicated documents for direct asset queries: `asset--{slug}.txt` (500-3K chars each). Without these, a query like "Tell me about GenWizard for SAP" would only match solution-level documents that mention the asset in passing. Source ID format: `asset.{slug}`.

### Solution Companion JSON Structure

Base fields (always included, exempt from section filtering):
- `name`, `slug`, `uid`, `deep_link`

Filterable sections:

| Section | Contents |
|---------|----------|
| `kx_documents` | List of `{title, url, source}` |
| `experts` | List of `firstname.lastname@accenture.com` emails |
| `experts_deep_link` | URL to ARC experts page |
| `offerings` | List of offering names |
| `asset_summary` | Counts by category, genai, featured |
| `assets` | Array of asset entries with links, catalog_links, client_stories, contacts, is_demo |
| `industries` | List of industry names |
| `services` | List of service names |

### Asset JSON Structure

Base fields (always included):
- `name`, `slug`, `em_slug`

Filterable sections:

| Section | Contents |
|---------|----------|
| `catalog_links` | `direct_url`, `demo_video`, `microsite`, `product_roadmap`, `additional_docs`, `press_release` |
| `client_stories` | List of `{client_name, title, description, url}` |
| `benefits` | List of benefit strings |
| `description` | `description`, `short_description`, `use_case` |
| `contacts` | `owner` (email), `poc` (semicolon-separated emails), `sponsor` (email) |
| `solutions` | List of solution slugs this asset appears in |
| `metadata` | `platform`, `asset_type`, `is_genai`, `is_demo`, `is_monetized`, `is_catalogued`, `onboarding_status`, `version_uid` |

### Example: Solution Companion (abbreviated)

From `output/companions/advanced-ai.json`:

```json
{
  "slug": "advanced-ai",
  "name": "Advanced AI",
  "uid": "579edf2a-b498-493f-9428-dc764a420f81",
  "deep_link": "https://reinventionconsole.accenture.com/...",
  "industries": ["Cross Industry"],
  "services": ["Consulting", "Multi Service", "Operations", "Strategy", "Technology"],
  "offerings": ["Design and Build", "Operationalize", "Strategy"],
  "experts": ["john.smith@accenture.com", "..."],
  "kx_documents": [{"title": "...", "url": "...", "source": "..."}],
  "asset_summary": {"total": 42, "genai_count": 28, "featured_count": 5},
  "assets": [
    {
      "name": "AI Refinery",
      "uid": "...",
      "category": "Platforms & Products",
      "is_featured": true,
      "links": {"Stage 0": "https://..."},
      "catalog_links": {"demo_video": "https://...", "direct_url": "https://..."},
      "client_stories": [{"client_name": "...", "url": "..."}],
      "contacts": {"owner": "...", "poc": "..."},
      "is_demo": true
    }
  ]
}
```

---

## 3. Pipeline Steps

Every user query passes through up to 10 steps. The following uses "What solutions do we have for energy companies?" as a running example.

### Pre-step: Context Enrichment

**Component:** `conversation_context.py` — `ConversationContext.enrich()`

**What it does:** Resolves pronouns and implicit references in multi-turn conversations. Only fires on follow-up turns (not the first turn). An LLM rewrites the latest message as a standalone query.

**Input:** Raw user message + conversation history (up to 10 prior turns with entity context).

**Output:** Self-contained query string.

**Prompt summary:** Replace pronouns ("it", "this", "that") with entity names from context. Carry forward question types on pivots ("now for X instead"). Return as-is if already self-contained. See `conversation_context.py` for full prompt.

**Example:** For a first turn, "What solutions do we have for energy companies?" passes through unchanged. On a follow-up "Tell me more about the SAP one", this would be enriched to "Tell me more about the Energy Enterprise Transformation on SAP Technologies solution."

### Step 0: Relevance Gate

**Component:** `relevance_detector.py` — `is_arc_relevant()`

**What it does:** Classifies the query as relevant or irrelevant to ARC enterprise knowledge. Stops off-topic queries before they consume further LLM calls.

**Input:** Query string.

**Output:** Boolean (RELEVANT / NOT_RELEVANT).

**Prompt summary:** The prompt defines what ARC contains (147 solutions, ~1,560 assets, client stories, competitive positioning, etc.) and what it does not (general knowledge, competitor data, corporate info, technical docs). Outputs a single word. See `relevance_detector.py` for full prompt.

**Fallback:** Fails open — if the LLM call errors, returns `True` (relevant). Better to over-retrieve than silently reject.

**Example:** "What solutions do we have for energy companies?" → RELEVANT. A query like "How does blockchain work?" → NOT_RELEVANT (stopped here, 1 LLM call total).

### Step 1: Query Optimization

**Component:** `query_optimizer.py` — `optimize_query()`

**What it does:** Rewrites the user query for better embedding-based retrieval. Strips conversational noise, expands vague terms, preserves entity names.

**Input:** Query string.

**Output:** Query.

**Prompt summary:** Output exactly one search query. Strip noise ("I'm looking for", "can you help"). Preserve specific names and technologies exactly. Expand vague terms with domain language.See `query_optimizer.py` for full prompt.

**Fallback:** If LLM fails, returns the original query as-is.

**Example:** "What solutions do we have for energy companies?" → "Accenture energy sector enterprise solutions and transformation capabilities"

### Step 1b: Dual-Query Strategy

**Component:** `retrieval_service.py` — `retrieve()`

**What it does:** Sends both the original user query and the optimized query to retrieval. Results are deduplicated by chunk ID. This prevents optimization regressions e.g., exact entity name matches in the original query are preserved even if the optimizer rewrites them away.

**Input:** Original query + optimized query from Step 1.

**Output:** Combined, deduplicated query list.

**Example:** Sub-queries become: ["What solutions do we have for energy companies?", "Accenture energy sector enterprise solutions and transformation capabilities"]. Both are sent to Step 2.

### Step 2: Vector Retrieval

**Component:** `retrieval_service.py` → EM API at `{EM_BASE_URL}/v1/retrieval`

**What it does:** Queries Enterprise Memory for each sub-query. Uses Cohere embedding and Milvus hybrid search. Returns top 30 chunks per query (`RETRIEVAL_FETCH_K = 30`).

**Input:** Query list, JWT token, tenant headers (`tenant-id: em_arc`, `classification-context: arc_data`, `language: en`).

**Output:** List of chunks, each with `source_id`, `file_name`, `similarity_percentage`, `chunk_text`.

**Example:** Returns ~33 chunks from energy-related solutions. Top chunk: `source_id=energy-enterprise-transformation-on-sap-technologies`, `file_name=...-discovery.txt`, `similarity_percentage=73.9%`.

### Step 3: Entity Identification

**Component:** `selection_service.py` — `identify_entities()`

**What it does:** Mechanical parsing (no LLM). Extracts unique entities from chunk metadata. Parses `source_id` to determine slug and type (`asset.` prefix = asset, otherwise solution). Aggregates per entity: confidence (max similarity), chunk count, content types hit (from `file_name` parsing).

**Input:** All chunks from Step 2.

**Output:** List of `Entity` objects with `entity_type`, `slug`, `confidence`, `chunk_count`, `content_types`. All entities passed forward.

**Example:** Identifies entities including `energy-enterprise-transformation-on-sap-technologies` (solution, confidence 73.9%, 8 chunks, types: discovery, narrative, business-context, etc.).

### Step 4: LLM Selection and Section Filtering

**Component:** `selection_service.py` — `select_entities()`

**What it does:** LLM receives the user query and candidate entity list, then outputs which entities to load companion data for and which data sections are relevant.

**Input:** Query string and candidate list from Step 3.

**Output:** Two-line structured response:
```
ENTITIES: energy-enterprise-transformation-on-sap-technologies
SECTIONS: offerings, asset_summary, assets, industries, services
```

**Prompt summary:** Select entities relevant to user intent. Prefer fewer, highly relevant entities. Select sections based on what the user is asking about — a demo query needs `assets`/`catalog_links`, a contacts query needs `experts`/`contacts`. Available sections differ by entity type (8 solution sections, 7 asset sections). See `selection_service.py` for full prompt.

**Fallback:** If LLM fails, loads top 3 entities by confidence with all sections.

**Example:** For an energy solutions discovery query, selects `energy-enterprise-transformation-on-sap-technologies` with sections `offerings, asset_summary, assets, industries, services`.

### Step 5: Load, Filter, Budget

**Component:** `selection_service.py` — `load_companion()`

**What it does:** Loads companion JSON files for selected entities, applies section filtering, and enforces a character budget.

**Input:** Selected entity slugs and selected section names from Step 4.

**Output:** Loaded and filtered companion data attached to each `Entity` object.

**Process:**

1. **Load:** Solutions from `output/companions/{slug}.json`, assets from `output/assets/{slug}.json`.
2. **Filter:** Always include base fields (solution: name/slug/uid/deep_link; asset: name/slug/em_slug). Keep only the sections specified by Step 4. Discard everything else.
3. **Budget check:** If total character count exceeds `COMPANION_BUDGET_CHARS` (40,000 chars from `config.py`), reduce the lowest-priority entity to base fields only. Re-check, repeat until under budget. Within oversized asset arrays, truncate: featured assets first, cap at `ASSETS_TRUNCATE_LIMIT` (15).

**Example:** Loads `energy-enterprise-transformation-on-sap-technologies.json`, keeps only offerings/asset_summary/assets/industries/services sections. Total ~8K chars, well under budget.

### Step 6: Package

**Component:** `retrieval_service.py` — `retrieve()` return

**What it does:** Bundles all pipeline outputs into a `SelectionResult` for the synthesis step.

**Input:** Chunks from Step 2 and entities with companion data from Step 5 and metadata (sub-queries, content types, selection method, budget chars).

**Output:** `SelectionResult` with `.entities`, `.chunks`, `.metadata`.

### Step 7: Synthesis

**Component:** `demo_synthesis.py` — `build_synthesis_context()` and LLM call

**What it does:** Builds a context block from chunks and companion data, then has an LLM generate a natural language response.

**Input:** `SelectionResult` from Step 6 and user query.

**Output:** Synthesized response string.

**Context building:** Renders top 10 chunks (source ID and text), then for each entity with companion data: solution name, console deep link, expert contacts, KX document titles/URLs, assets with featured status and links (solution-level and catalog-level), client stories with URLs, contacts (owner/poc/sponsor), benefits, and solutions list.

**Prompt summary:** Base response only on provided knowledge. Include deep link URLs for solutions. Include demo/Stage 0 URLs for assets. Include expert emails when asked about contacts. Include client story URLs. Do not hallucinate. Synthesize into natural language, not raw data. See `demo_synthesis.py` for full prompt.

**Example:** Produces a response describing the Energy Enterprise Transformation on SAP Technologies solution with its console link, key assets, and industry context.

## 4. Key Source Files

| Component | File | Key Functions/Constants |
|-----------|------|----------------------|
| Context enrichment | `conversation_context.py` | `ConversationContext.enrich()`, `CONTEXT_ENRICHMENT_PROMPT` |
| Relevance gate | `relevance_detector.py` | `is_arc_relevant()`, `RELEVANCE_SYSTEM_PROMPT` |
| Query optimization | `query_optimizer.py` | `optimize_query()`, `OPTIMIZER_SYSTEM_PROMPT` |
| Retrieval orchestration | `retrieval_service.py` | `retrieve()`, `RETRIEVAL_FETCH_K` (30) |
| Chunk retrieval | `retrieval_service.py` | `retrieve_chunks()` |
| Entity identification | `selection_service.py` | `identify_entities()`, `Entity` dataclass |
| LLM selection | `selection_service.py` | `select_entities()`, `SELECTION_SYSTEM_PROMPT`, `CANDIDATE_LIMIT` (5) |
| Section vocabulary | `selection_service.py` | `SOLUTION_SECTIONS`, `ASSET_SECTIONS`, `SOLUTION_BASE_FIELDS`, `ASSET_BASE_FIELDS` |
| Companion loading | `selection_service.py` | `load_companion()` |
| Synthesis | `demo_synthesis.py` | `build_synthesis_context()`, `synthesize()`, `SYNTHESIS_SYSTEM_PROMPT` |
| Configuration | `config.py` | `COMPANION_BUDGET_CHARS` (40,000), `ASSETS_TRUNCATE_LIMIT` (15), `EM_BASE_URL`, `EM_TENANT_ID` |

See [Test Case Appendix](04-test-case-appendix.md) for per-query examples of the pipeline in action, and [Design Decisions](05-design-decisions.md) for the rationale behind each architectural choice.
