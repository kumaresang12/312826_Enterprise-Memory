# Companion Data Redesign

Redesign of the supporting JSON data architecture for the MEM-2120 ARC spike. The current companion data has gaps (missing links, dropped fields, fragmented data across stores) that prevent the system from returning complete, accurate information to users. This spec addresses those gaps and introduces LLM-driven selection of companion data at retrieval time.

## Problem

The spike's two-layer architecture is sound: prose documents in Milvus for vector search, structured JSON loaded after retrieval for precision (URLs, contacts, metadata). But the companion data generation has significant gaps:

1. **Demo links fragmented.** 492 assets have demo URLs only in the asset catalog, 76 only in solution companions. The two stores never merge at synthesis time.
2. **`is_demo` flag dropped.** 292 assets flagged as having demos in the source data, but the flag never reaches any JSON. 150 of those have no demo URL at all.
3. **Client story URLs dropped entirely.** 192 unique (asset, story URL) pairs loaded by `data_loader` but never written to any JSON file.
4. **Contact data incomplete.** Solution expert names are parsed but garbled (regions and names concatenated). Asset `sponsor` field loaded but dropped. Experts deep link not included.
5. **Fields loaded but never output.** `benefits`, `use_case`, `description`, `short_description`, `sponsor`, `version_uid`, `is_demo` all loaded by `data_loader` but excluded from output.
6. **Mechanical JSON selection.** Entity type determines which JSON file is loaded (solution companion OR asset catalog, never both intelligently). No awareness of user intent.

## Design Principles

- **If we have a URL, the LLM should be able to cite it.** No data left behind.
- **Free-form link labels are preserved as-is.** They carry semantic value ("GenWizard for SAP - Client Scenarios & Demos" is more useful than a normalized "demo" category).
- **Each JSON file is self-contained for its scope.** Loading a file gives you the complete picture for that entity without cross-referencing other files.
- **LLM-driven selection replaces mechanical rules.** The LLM decides which files and which sections to load based on user intent and chunk relevance.
- **Per-solution links stay in solution companions.** Asset files contain stable data only. This keeps asset files small (widely-shared assets like Transformation GPS appear in 107 solutions).

## Data Architecture

### Asset JSON Files

One per unique asset at `output/assets/{slug}.json`. Replaces the single `asset_catalog.json`.

**Always-included base fields** (exempt from section filtering):
- `name`, `slug`, `em_slug` (identity)

**Filterable content sections:**

| Section | Contents | Source |
|---------|----------|--------|
| `catalog_links` | `direct_url`, `demo_video`, `microsite`, `product_roadmap`, `additional_docs`, `press_release` | Asset Extract Excel |
| `client_stories` | List of `{client_name, title, description, url}` | Asset Extract Excel |
| `benefits` | List of benefit strings | Asset Extract Excel |
| `description` | `description`, `short_description`, `use_case` text fields | Asset Extract Excel |
| `contacts` | `owner` (email), `poc` (semicolon-separated emails), `sponsor` (email) | Asset Extract Excel |
| `solutions` | List of solution slugs this asset appears in | SolutionComponent.csv |
| `metadata` | `platform`, `asset_type`, `asset_sub_type`, `is_genai`, `is_demo`, `is_monetized`, `is_catalogued`, `onboarding_status`, `version_uid` | Asset Extract Excel |

### Solution Companion JSON Files

One per solution at `output/companions/{slug}.json`. Same structure as today with these additions:

**Always-included base fields** (exempt from section filtering):
- `name`, `slug`, `uid` (identity)
- `deep_link` (primary console URL)

**Filterable content sections:**

| Section | Contents | Changes from current |
|---------|----------|---------------------|
| `kx_documents` | List of `{title, url, source}` | Unchanged |
| `experts` | List of `firstname.lastname@accenture.com` emails | **Changed:** parsed from garbled Content field, extracting dotted-name tokens |
| `experts_deep_link` | URL to ARC experts page | **New:** from DeepLink field in experts CSV |
| `offerings` | List of offering names | Unchanged |
| `asset_summary` | Counts by category, genai, featured | Unchanged |
| `assets` | Array of asset entries (see below) | **Enriched** with catalog-level stable links |
| `industries` | List of industry names | Unchanged |
| `services` | List of service names | Unchanged |

**Enriched asset entries** within the `assets` array:

Each asset entry retains its existing fields (`name`, `uid`, `category`, `sub_category`, `is_featured`, `offerings`, `links`) and gains:

| New field | Contents | Source |
|-----------|----------|--------|
| `catalog_links` | `direct_url`, `demo_video`, `microsite`, `product_roadmap`, `additional_docs`, `press_release` | Asset Extract Excel |
| `client_stories` | List of `{client_name, title, description, url}` | Asset Extract Excel |
| `contacts` | `owner`, `poc`, `sponsor` | Asset Extract Excel |
| `is_demo` | Boolean | Asset Extract Excel |

**Note on duplication:** Client stories are stored per asset in the source data, not per solution-asset pair. The same client stories will appear in every solution companion that includes a given asset. This is an intentional trade-off for self-containment — loading a solution companion gives the complete picture without cross-referencing asset files.

## Retrieval Pipeline Changes

### Current Flow (unchanged)

| Step | Component | Purpose |
|------|-----------|---------|
| Pre-step | `conversation_context.py` | Multi-turn reference resolution |
| 0 | `relevance_detector.py` | LLM gate — reject off-topic queries |
| 1 | `query_optimizer.py` | LLM query rewrite |
| 2 | `retrieval_service.py` | Cohere embedding, Milvus hybrid search, top-30 chunks |

### Revised Steps 3-5

**Step 3: Mechanical entity identification** (`selection_service.identify_entities()`)

Parses chunk metadata and produces a candidate list. Each candidate includes:

- `slug` — entity identifier
- `entity_type` — "solution" or "asset" (from `source_id` prefix)
- `confidence` — best similarity score across its chunks
- `chunk_count` — how many chunks this entity contributed
- `content_types_hit` — which document types surfaced (from `file_name` parsing). For asset entities, set to `["asset"]` (asset file names don't encode a document type).

All identified entities are passed forward. No top-K cutoff. No minimum similarity floor — the LLM handles all filtering.

**Step 4: LLM-driven JSON selection** (`selection_service.select_entities()`)

Replaces the current mechanical disambiguation. Single LLM call that outputs both entity selection and section filtering.

Input:
- User query
- Full candidate list from Step 3

Output format:
```
ENTITIES: slug-a, slug-b, slug-c
SECTIONS: assets, catalog_links, contacts
```

The LLM is instructed to:
- Select entities relevant to the user's intent
- Consider chunk count and confidence as signals of retrieval depth
- Be selective — prefer fewer, highly relevant entities over many marginal ones, weighing completeness against context size
- Select which data sections are relevant to this query from a predefined vocabulary

Section vocabulary (defined in the prompt):

| Entity type | Available sections |
|-------------|-------------------|
| Solution | `kx_documents`, `experts`, `experts_deep_link`, `offerings`, `asset_summary`, `assets`, `industries`, `services` |
| Asset | `catalog_links`, `client_stories`, `benefits`, `description`, `contacts`, `solutions`, `metadata` |

Sections are global across all selected entities. If the LLM selects `[assets, contacts]`, both sections are kept for all loaded entities.

**Fallback:** If the LLM call fails (timeout, malformed response, parse error), load companions for the top 3 entities by confidence with all sections included.

**Step 5: Load and filter** (`selection_service.load_companion()`)

- Solutions: load from `output/companions/{slug}.json`
- Assets: load from `output/assets/{slug}.json`
- For each loaded file: always include base fields, extract only the sections specified by Step 4, discard the rest

**Post-load budget check:** After all files are loaded and filtered, measure total character count. If it exceeds a configurable threshold (`config.py`), trim from the bottom of the entity list (the LLM returns entities in priority order). Reduce the lowest-priority entity to **base fields only** (name, slug, deep_link) rather than dropping it entirely — this prevents the synthesis LLM from hallucinating URLs for entities it sees in chunks but has no companion data for. Re-check, repeat until under budget. If a single entity's filtered data exceeds the budget (e.g., a solution with 60 assets), truncate within the section deterministically (featured assets first, cap at N entries).

### Remaining Steps (unchanged)

| Step | Component | Purpose |
|------|-----------|---------|
| 6 | `retrieval_service.py` | Package chunks + filtered companion data + metadata |
| 7 | `demo_synthesis.py` | LLM synthesis |

## Generation-Time Changes

### companion_data_generator.py

**`generate_solution_companions()`** — modifications:

- For each asset in the `assets` array, look up the asset in `asset_extract` and add: `catalog_links` (6 stable link fields), `client_stories` (with URLs), `contacts` (owner, poc, sponsor), `is_demo` flag
- Parse experts: extract dotted-name tokens from the Content field (tokens containing `.` that aren't URLs), convert to `firstname.lastname@accenture.com` format
- Add `experts_deep_link` field using the DeepLink template from the experts CSV row, substituting the console base URL

**New: `generate_asset_files()`** — replaces `generate_asset_catalog()`:

- Produces one JSON file per unique asset at `output/assets/{slug}.json`
- Includes all fields currently in the asset catalog plus: `client_stories` (with URLs), `benefits`, `description`, `short_description`, `use_case`, `is_demo`, `sponsor`
- Computes `em_slug` using the same `_asset_source_id()` logic for retrieval-time lookup

### data_loader.py

No changes. Already loads all required fields. The generators will now consume what was previously dropped.

### document_generator.py

No changes. Prose documents for Milvus are unaffected.

## Synthesis Integration

### demo_synthesis.py

- **No logic changes to companion data rendering.** Section filtering happens at load time. `build_synthesis_context()` renders whatever companion data is present.
- **Add contact rendering.** When companion data includes contacts (expert emails, experts deep link, owner, poc, sponsor), render them in the context block so the synthesis LLM can cite them.
- **Synthesis prompt tuning.** The existing prompt is generic enough to work with the new data types, but should be updated during implementation to explicitly mention contacts ("include expert email addresses when the user asks about contacts") and client stories ("include client story URLs when referencing engagement references").

## Evaluation

### New metrics and test cases

**Companion data completeness checks** — add to existing `TestResult`:
- `companion_has_demo_links` — does the loaded companion have demo-related URLs?
- `companion_has_client_stories` — does it have client story URLs?
- `companion_has_contacts` — does it have expert emails, owner, or poc?

**Section filtering tracking:**
- Log which entities and sections the LLM selected per query
- Track fallback trigger rate
- Track budget check trigger rate

**New test cases:**

| Query | What it tests |
|-------|---------------|
| "What's the demo for GenWizard for SAP?" | Demo URLs present in asset companion data |
| "Who should I contact about the Energy SAP solution?" | Expert emails + experts deep link returned |
| "What client stories does Transformation GPS have?" | Client story URLs returned |
| "Show me demos for the Indirect Spend Management solution's assets" | Catalog-level demo_video links present in solution companion asset entries |

**Existing unit tests:** `test_companion_data_generator.py` and `test_selection_service.py` test the current generation and selection logic. These will need updating for the new file structure (individual asset files replacing the catalog) and new selection approach (LLM-driven with section filtering).

## File Structure

```
output/
  companions/             # Solution companions (enriched)
    {solution-slug}.json
  assets/                 # Individual asset files (new, replaces asset_catalog.json)
    {asset-slug}.json
  solution_documents/     # Prose for Milvus (unchanged)
  asset_documents/        # Prose for Milvus (unchanged)
  indexes/                # Cross-entity indexes (unchanged)
```

## Configuration

New values in `config.py`:

| Config | Purpose | Default |
|--------|---------|---------|
| `COMPANION_BUDGET_CHARS` | Post-load budget threshold for total companion data | 40000 |
| `ASSETS_TRUNCATE_LIMIT` | Max asset entries per solution when truncating within section | 15 |

## Design Decisions Log

| Decision | Rationale |
|----------|-----------|
| Individual asset files instead of single catalog | Consistent pattern with solution companions. LLM selection requests specific slugs. |
| Per-solution links only in solution companions | Keeps asset files small. Transformation GPS in 107 solutions would be 30K+ tokens if all per-solution links were baked in. |
| LLM-driven selection (Approach 2: mechanical + LLM filter) | Mechanical identification is fast, deterministic, and provides a fallback. LLM handles judgement about relevance and context budget. |
| No fast path (always run LLM selection) | "Clear retrieval winner" does not equal "single file needed." The latency saving (1-3s) isn't worth the risk of missing files the user needs. |
| Global sections list (not per-entity) | Over-inclusion is bounded and harmless. Per-entity adds output complexity for a rare multi-intent scenario. Budget check is the safety net. |
| Section filtering on every query (not just over-budget) | Improves signal-to-noise for synthesis regardless of context size. |
| No minimum similarity floor | Dense embeddings rarely return below 40%. The LLM handles all filtering. YAGNI. |
| Always-included base fields | Identity + deep_link are tiny and almost always needed. Prevents accidental loss of the most important URL. |
| Preserve free-form link labels | "GenWizard for SAP - Client Scenarios & Demos" carries more context than a normalized "demo" label. |
| Expert emails extracted as dotted-name tokens | Region-name pairing is impossible (counts don't match). Emails are derivable. Experts deep link covers the full picture. |
