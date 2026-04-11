# Design Decisions

## 1. Executive Summary

This document records 10 specific design choices made during spike. Each decision was driven by data analysis of the ARC corpus (147 solutions, ~1,567 unique assets), evaluation results from 90 single-turn and 6 multi-turn test cases, and the practical constraints of LLM context windows and retrieval budgets. The decisions span data architecture (two-layer separation, document types, file granularity), retrieval strategy (dual-query, relevance gating), and runtime behaviour (LLM-driven selection, section filtering, budget management). Concrete numbers — 63K tokens per comprehensive solution JSON, 31 optimization regressions eliminated, 0/90 fallback trigger rate, 93% negative rejection — justify each choice over the alternatives considered.

## 2. Decisions

### Decision 1: Two-Layer Separation (Prose Docs vs Companion JSONs)

**Decision:** Separate ARC data into two layers: rich prose documents ingested into Milvus for semantic retrieval (Layer 1) and pre-built JSON files containing precise reference data loaded at runtime after entity selection (Layer 2).

**Rationale:** Data analysis showed that a comprehensive JSON export for even a small solution is approximately 63K tokens — far exceeding what can fit in LLM context alongside other solutions, chunks, and system prompts. However, the precise reference data that must be exact (URLs, identifiers, flags, categorizations) is only 4-5K tokens per solution. The narrative content that accounts for the remaining bulk is better served as retrievable documents where only the relevant chunks surface. This separation lets the LLM reason over prose (retrieved semantically) while receiving machine-precise links and metadata (loaded deterministically by slug).

**Alternatives considered:**
- (a) Single-layer: ingest everything into Milvus, including structured data — rejected because URLs, deep links, and contact emails embedded in chunk text get truncated, hallucinated, or lost during chunking. Precision data requires deterministic access, not probabilistic retrieval.
- (b) Single-layer: load full JSON per entity at runtime without Milvus — rejected because 63K tokens per solution means loading even 2-3 solutions exhausts the context window, leaving no room for the synthesis LLM to reason or for the user query itself.
- (c) Hybrid but with JSON in Milvus as separate chunks — rejected because structured JSON does not embed well semantically. A JSON blob containing `"demo_video": "https://..."` has poor cosine similarity to the query "show me a demo of this solution."

**Trade-offs:** Two data stores must be kept in sync during generation. The retrieval pipeline has additional steps (entity identification, companion loading) compared to a single-store design. See the [Pipeline Technical Document](01-pipeline-technical.md) for implementation details.

### Decision 2: 10 Document Types Per Solution

**Decision:** Generate up to 10 distinct document types per solution: discovery, narrative, business-context, usp, components, ecosystem, sustainability, value-metrics, evidence, and assets-in-context. Each targets a different retrieval intent.

**Rationale:** Monolithic documents dilute similarity scores. A single large document combining narrative, components, sustainability, and evidence content matches many queries weakly rather than matching the right query strongly. By splitting into focused types, a query about competitive differentiation retrieves `{slug}--usp.txt` with high similarity, while a query about client proof points retrieves `{slug}--evidence.txt`. Each type maps to a distinct category of user intent observed in evaluation (discovery, understanding, differentiation, implementation, ESG, proof points, metrics). The 10 types emerged from analysis of ARC's satellite data structure — each major satellite table maps to one document type.

**Alternatives considered:**
- (a) Single document per solution containing all content — rejected because a full solution document can reach 100K+ chars. Chunking it loses the semantic coherence of individual sections, and retrieval returns chunks from mixed contexts (a sustainability paragraph next to a components paragraph) that confuse the synthesis LLM.
- (b) Fewer types (3-4 broad categories) — rejected because collapsing types like ecosystem and sustainability into a single "context" document still dilutes similarity. The evaluation test cases showed that queries are specific enough to benefit from the granularity.
- (c) More types (one per satellite table, including BPM, Client Journey, Custom) — rejected because the additional satellite tables have sparse coverage across solutions and low differentiation from existing types. The 10 selected types cover 94-100% of retrieval intents in evaluation.

**Trade-offs:** More documents per solution (up to 1,470 total solution documents) increases the Milvus collection size and ingestion time. Content types with low coverage (sustainability at 56%) produce no document for some solutions, requiring the retrieval layer to handle missing types gracefully.

### Decision 3: Individual Asset JSON Files Instead of Single Catalog

**Decision:** Generate one JSON file per unique asset at `output/assets/{slug}.json` (~1,560 files) instead of a single monolithic `asset_catalog.json`.

**Rationale:** Transformation GPS appears in 107 solutions. A single asset catalog containing all ~1,567 assets would be loaded in its entirety whenever any asset is selected, wasting context budget on irrelevant entries. With individual files, the selection step requests specific slugs and loads only the needed files. This also establishes a consistent pattern with solution companions (one file per entity) and enables the section filtering logic to work uniformly across entity types.

**Alternatives considered:**
- (a) Single `asset_catalog.json` with runtime filtering by slug — rejected because the full catalog must still be loaded into memory and parsed before filtering. For a 1,567-entry catalog, this adds latency and memory overhead on every request, even when only 1-2 assets are needed.
- (b) Partitioned catalogs (e.g., by platform or category) — rejected because asset queries do not always align with partition boundaries. A query mentioning "GenWizard for SAP" and "Transformation GPS" would require loading multiple partitions. Individual files are simpler and always load exactly what is needed.
- (c) Database-backed asset lookup (Redis or PostgreSQL) — rejected as over-engineering for a spike. The file-based approach is sufficient for validation and can be migrated to a database in production without changing the selection interface.

**Trade-offs:** 1,560 individual files on disk instead of one. File system operations for listing and glob-matching are marginally slower than a single file read. The `em_slug` fallback search in `load_companion()` iterates asset files when a direct slug match fails.

### Decision 4: Intentional Duplication in Solution Companions

**Decision:** Duplicate asset-level data (client stories, demo links, contact information, catalog links) into every solution companion that includes that asset, rather than requiring cross-references to asset files.

**Rationale:** Self-containment is a design principle: loading a single solution companion file gives the complete picture for that entity without cross-referencing other files. This matters because the synthesis LLM receives companion data as a flat context block — it cannot follow references to other files. If a user asks "What demos does the Indirect Spend Management solution have?" the solution companion must contain the demo URLs for all its assets inline. The companion data redesign spec explicitly states this trade-off: "The same client stories will appear in every solution companion that includes a given asset."

**Alternatives considered:**
- (a) Normalize: store asset data only in asset files, reference by slug from solution companions — rejected because the synthesis LLM would need two separate data loads (solution companion + each referenced asset file) to answer a single question about a solution's assets. This doubles the selection complexity and still requires budget for all the asset files.
- (b) Normalize with pre-joining at load time — rejected because pre-joining at runtime adds latency and complexity equivalent to the generation-time duplication but repeated on every request rather than once during data generation.
- (c) Store only solution-specific fields (links, descriptions) in solution companions, omit stable fields (catalog_links, contacts) — rejected because the data analysis showed that 70.5% of multi-solution assets have varying descriptions across solutions and 94% have varying links. The "stable" fields are the minority and still needed for completeness.

**Trade-offs:** Increased total companion data size on disk. When an asset's stable data changes (e.g., a new demo URL), it must be regenerated across all solution companions that include it. The duplication is bounded: enriched asset entries within solution companions add catalog_links, client_stories, contacts, and is_demo per asset — roughly 500-2K chars per asset entry.

### Decision 5: LLM-Driven Selection Instead of Mechanical Rules

**Decision:** Use an LLM call (Step 4 in the pipeline) to select which entities and which data sections to load, replacing the previous mechanical approach where entity type alone determined file loading.

**Rationale:** Intent-dependent filtering cannot be achieved with static rules. A demo query needs `assets` and `catalog_links` sections; a contacts query needs `experts` and `contacts`; a discovery query needs most sections. The LLM receives the candidate list with confidence scores and chunk counts, then outputs both entity selection and section selection in a structured two-line format. Evaluation validated this approach: across 90 single-turn test cases, the fallback path (triggered when LLM selection fails) was invoked 0 times — a 0/90 fallback trigger rate. The LLM consistently produced parseable, relevant selections.

**Alternatives considered:**
- (a) Purely mechanical rules (top-K by confidence, fixed section mapping per query keyword) — rejected because keyword-based section mapping is brittle. The query "Who can help me with SAP Energy solutions?" needs contacts and experts, but keyword matching on "help" or "SAP" does not reliably surface those sections.
- (b) Two-stage LLM (one call for entities, one for sections) — rejected because a single call with structured output is sufficient and halves the latency cost. The section vocabulary is small enough (8 solution sections + 7 asset sections) to include in a single prompt.
- (c) No selection step — load companions for all retrieved entities — rejected because retrieval returns up to 30 chunks spanning many entities. Loading companions for all of them would routinely exceed the 40,000-character budget and waste synthesis context on marginally relevant entities.

**Trade-offs:** One additional LLM call per query (Step 4), adding 1-3 seconds of latency. The LLM selection is non-deterministic, though temperature=0.0 minimizes variance. A fallback to top-3 entities with all sections ensures availability when the LLM call fails.

### Decision 6: Dual-Query Retrieval (Original + Optimized)

**Decision:** Always include the original user query alongside LLM-optimized sub-queries when searching Milvus. Results are merged and deduplicated by chunk ID.

**Rationale:** The April 10 evaluation run found 31 optimization regressions — queries where the LLM optimizer rewrote the query in a way that diluted exact entity name matches. For example, "Tell me about GenWizard for SAP" was optimized to "SAP development acceleration generative AI tool" which lost the exact asset name match. The April 11 run with dual-query retrieval reduced regressions to 0. The implementation prepends the original query to the sub-queries list when the optimizer is enabled: `sub_queries = [query.strip()] + sub_queries`. Results from all queries are merged with chunk-level deduplication (`seen_ids` set).

**Alternatives considered:**
- (a) Skip optimization entirely — rejected because optimization genuinely helps for vague or multi-faceted queries. A query like "help me build a proposal for energy transformation" benefits from decomposition into sub-queries targeting different document types.
- (b) Optimize only when the original query has low retrieval confidence — rejected because determining "low confidence" requires running the original query first, then conditionally running optimized queries — doubling latency for the common case.
- (c) Blend original and optimized at the embedding level (average embeddings) — rejected because embedding averaging loses the distinctness of both signals. The original query's exact-match signal and the optimized query's semantic expansion are complementary, not averageable.

**Trade-offs:** More EM API calls per query (N+1 instead of N, where N is the number of sub-queries). The deduplication step adds minor overhead. Total chunk count may increase, giving the selection step more candidates to evaluate.

### Decision 7: Section Filtering on Every Query

**Decision:** Apply section filtering to loaded companion data on every query, not only when the budget is exceeded. The LLM selection step always outputs a `SECTIONS` line specifying which data sections are relevant.

**Rationale:** The companion data budget is 40,000 characters (`COMPANION_BUDGET_CHARS` in `config.py`). Section filtering keeps loaded data well below this threshold on most queries, but its primary purpose is signal-to-noise improvement for the synthesis LLM. A solution companion with all sections can include offerings, industries, services, KX documents, experts, asset summaries, and full asset arrays — most of which are irrelevant to a query about demos. Filtering to only `assets` and `catalog_links` gives the synthesis LLM a focused context, improving response quality regardless of whether the budget would have been exceeded.

**Alternatives considered:**
- (a) Filter only when over budget — rejected because even under-budget responses benefit from reduced noise. The synthesis LLM performs better when it does not have to sift through irrelevant sections to find the relevant data.
- (b) No section filtering; rely on the synthesis LLM to ignore irrelevant sections — rejected because synthesis LLMs are prone to including data simply because it is present in context. Providing only relevant sections reduces the risk of off-topic content in responses.
- (c) Predefined section profiles per query category (demo profile, contact profile, general profile) — rejected because query categories are fuzzy and a single query can span multiple intents. The LLM-driven approach handles mixed-intent queries naturally.

**Trade-offs:** The LLM selection prompt is slightly more complex (must specify section vocabulary and instruct the model to output sections). Over-inclusion is possible if the LLM selects too many sections, though the budget check acts as a safety net. When the LLM fails to output a `SECTIONS` line, the fallback loads all sections (`section_names = None`).

### Decision 8: Budget Management with Graceful Degradation

**Decision:** When total companion data exceeds the 40,000-character budget, reduce the lowest-priority entity to base fields only (name, slug, deep_link) rather than dropping it entirely. If still over budget, remove entities from the bottom of the priority-ordered list.

**Rationale:** The synthesis LLM sees both retrieved chunks and companion data. If an entity appears in chunks but has no companion data at all, the LLM may hallucinate URLs or metadata for it — it "knows" the entity exists from the chunks but has no ground truth for precise fields. By retaining base fields (identity + deep_link), the LLM can at minimum cite the correct deep link rather than inventing one. The `ASSETS_TRUNCATE_LIMIT` of 15 handles the within-section case: solutions with 60+ assets have their asset arrays capped at 15 entries, prioritizing featured assets first.

**Alternatives considered:**
- (a) Hard drop: remove over-budget entities entirely — rejected because this creates an inconsistency between chunks (which mention the entity) and companion data (which does not), leading to hallucinated links and metadata.
- (b) Proportional trimming: reduce all entities equally — rejected because the LLM returns entities in priority order. Trimming high-priority entities to make room for low-priority ones degrades the most relevant results.
- (c) No budget management; trust the LLM to select conservatively — rejected because LLM selection is not always conservative enough. A query matching many solutions can produce selections that individually are reasonable but collectively exceed the budget.

**Trade-offs:** Low-priority entities lose their detailed companion data, meaning the synthesis LLM may produce thin responses for them. The deterministic truncation within asset arrays (featured first, then alphabetical, capped at 15) may omit a non-featured asset that is specifically relevant to the query.

### Decision 9: Relevance Gate as Step 0

**Decision:** Run a lightweight LLM classifier before any retrieval to determine whether the query is relevant to ARC enterprise knowledge. Reject off-topic queries before they trigger 3 additional LLM calls (optimizer, selection, synthesis). Fail open on errors.

**Rationale:** Evaluation showed a 100% negative rejection rate (13/13 off-topic test cases correctly rejected). The gate prevents wasted compute: each rejected query saves the cost of query optimization, Milvus retrieval, LLM selection, and LLM synthesis. The fail-open design (`return True` on exception) ensures that classifier errors never block legitimate queries. The implementation uses temperature=0.0 and max_tokens=10 for minimal latency.

**Alternatives considered:**
- (a) No relevance gate; rely on retrieval returning low-similarity chunks for off-topic queries — rejected because low-similarity chunks still trigger selection and synthesis LLM calls. The synthesis LLM may attempt to answer using marginally related content rather than declining, producing misleading responses.
- (b) Keyword-based gate (regex or keyword list) — rejected because ARC's scope is broad (147 solutions across dozens of industries) and keyword lists cannot capture the semantic boundary between "Accenture solution capabilities" and "general technology questions."
- (c) Fail-closed on errors (reject query if classifier fails) — rejected because false negatives are more damaging than false positives. A user blocked from asking a legitimate question has a worse experience than a user whose off-topic query runs through retrieval and returns no results.

**Trade-offs:** One additional LLM call on every query, including relevant ones. The 93% rejection rate means 7% of off-topic queries still pass through (the pricing false positive). The relevance prompt must be maintained as ARC's scope evolves.

### Decision 10: Per-Asset Prose Documents (Deduplicated)

**Decision:** Generate one prose document per unique asset (`asset--{asset-slug}.txt`) for ingestion into Milvus, deduplicated across solutions. This produces approximately 1,560 additional documents, each 500-3K characters.

**Rationale:** Without per-asset documents, a query like "Tell me about GenWizard for SAP" only matches solution-level documents where GenWizard is mentioned in passing (within `assets-in-context` or `discovery` documents). The match is indirect and low-confidence because the solution document's primary subject is the solution, not the asset. Per-asset documents give the retrieval layer a direct, high-confidence match for asset-specific queries. The documents contain the asset's core identity: version description, aggregated benefits, use cases, platform, target industries, GenAI status, and onboarding status — all rendered as natural language prose for effective embedding.

**Alternatives considered:**
- (a) No asset documents; rely on solution-level `assets-in-context` documents — rejected because solution-specific asset descriptions vary across solutions (70.5% have varying AssetDescription, 89.7% have varying ChallengeDescription). A query about the asset itself, not in the context of any solution, needs a canonical asset document.
- (b) Asset documents with per-solution variants (one per asset-solution pair) — rejected because this would produce ~1,992 documents (one per row in AssetDetails.csv) with high redundancy. The deduplicated fields (platform, benefits, use cases, type, status) are consistent across solutions, so one document per asset suffices for direct asset retrieval. Solution-specific context is covered by the `assets-in-context` document type.
- (c) Include asset data only in companion JSONs, skip Milvus entirely — rejected because companion data is loaded after retrieval and selection, not during retrieval. Without asset documents in Milvus, asset-specific queries have no path to surface the asset as a candidate entity in the first place.

**Trade-offs:** ~1,560 additional documents increase the Milvus collection size by roughly 50%. The documents are intentionally short (500-3K chars) to avoid diluting solution-level retrieval. Assets shared across many solutions (Transformation GPS in 107 solutions) get a single document rather than one per solution, keeping the collection manageable.
