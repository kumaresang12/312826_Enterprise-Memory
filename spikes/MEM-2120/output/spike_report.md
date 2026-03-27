# Spike Report: Solution & Asset Enrichment for Method One Journeys

## 1. Spike Goal

Method One's existing two-phase retrieval selects a **Standard Approach (SA)** for a given user query, returning SA plan steps (phase, stepNumber, stepName, stepDescription). These steps describe *how* to execute a methodology.

What's missing is the *what* — the concrete tools, platforms, assessments, and accelerators that support execution. This spike investigates adding a **Phase 3** to the retrieval pipeline that, given the selected SA, retrieves the most relevant **Solution** from Enterprise Memory and returns its linked **Assets** and **KX documents**.

The key question: can we use vector search + LLM selection over solution data to accurately match a user's query to the right solution from a catalog of 147, and can that solution's pre-built asset data provide meaningful value alongside the SA plan?

## 2. Exploratory Data Analysis

### 2.1 Data Sources

There are **20 satellite CSVs** in total, each containing a different "element" of solution data (Narrative, CSuite, USP, Components, Methods, ClientJourney, etc.). The master list is `Prod_vw_ProdReadyST`, which defines the **147 production-ready solutions**.

All satellite CSVs share the same schema:

| Column | Description |
|--------|-------------|
| `UId` | Solution identifier (UUID) |
| `EntityName` | Human-readable solution name |
| `ElementName` | Type of content (e.g., "SolutionNarrative") |
| `UniqueUId` | Unique record identifier |
| `Title` | Section title within the element |
| `Description` | Section description (typically short) |
| `Content` | Rich HTML content (the main body) |
| `LastModifiedDate` | Last update timestamp |
| `DeepLink` | URL template to Reinvention Console |

In addition to the satellite CSVs, there are **3 asset mapping files**:

| File | Rows | Purpose |
|------|------|---------|
| `SolutionComponent.csv` | 2,219 | Maps solutions to assets with category/sub-category |
| `AssetDetails.csv` | 1,992 | Per-asset descriptions, challenges, outcomes, links |
| `Solutions Asset & Platform Element Description.csv` | 757 | Solution-level overview descriptions |

### 2.2 Satellite CSV Coverage

Of the 20 available satellite CSVs, four were selected for summary generation based on content quality and relevance:

| Satellite | Rows | Unique Solutions | Coverage | Empty Fields |
|-----------|------|-----------------|----------|--------------|
| STSolutionNarrative | 147 | 147 | **100%** | 0 |
| STCSuite | 147 | 147 | **100%** | 0 |
| STUSP | 146 | 146 | **99.3%** | 0 |
| STSolutionComponents | 146 | 146 | **99.3%** | 0 |

The single solution missing from USP and Components is **"Generative AI (Greater China)"** — a regional variant with incomplete data.

**Why these four?** Each provides a distinct signal for vector retrieval:

- **STSolutionNarrative** — Business context, value proposition, quantified benefits. This is the richest narrative source and has 100% coverage.
- **STCSuite** — Executive-level challenges and industry pain points. Provides the "why" behind each solution.
- **STUSP** — Competitive positioning and differentiation. Contains the terms that distinguish similar solutions (e.g., what makes the Energy SAP solution different from the Utilities SAP solution).
- **STSolutionComponents** — Technical capabilities and implementation details. Contains technology-specific terms (SAP S/4HANA, myConcerto, GenWizard) that help match technical queries.

**Excluded satellites and reasons:**

| Satellite | Reason for Exclusion |
|-----------|---------------------|
| ST360 | Structured KPI lists, not narrative text — poor for embedding |
| STClientJourney | Generic templated stages, nearly identical across solutions |
| STMethods | Method One method references — redundant with SA data |
| STBusiness Process Management | Sparse coverage, highly structured |
| STEcoSystem, STExperts | Partnership/people data — not query-relevant |
| STInnovation, STSustainability | Sparse, niche topics |
| STLearning, STThoughtLeadership | Supplementary content, low differentiating value |

### 2.3 Asset Data Coverage

The asset mapping data covers all 147 solutions:

| Metric | Value |
|--------|-------|
| Total asset-solution mappings | 2,219 |
| Unique assets | 668 |
| Unique solutions with assets | 169 (includes 22 non-ProdReady) |
| ProdReady solutions with assets | **147/147 (100%)** |

Assets are organized into **4 root categories** and **30 sub-categories**:

| Root Category | Mappings | Unique Assets | Example Sub-Categories |
|---------------|----------|---------------|----------------------|
| Solution Specific Assets | 1,293 | 363 | Data/AI, Technology, BPM, Industry-specific |
| Foundation Assets | 477 | 197 | Assessments, Value Cases, Data & Benchmarks, ETB |
| Delivery Platforms | 377 | 104 | GenWizard, SynOps, Products, Metaverse |
| Enterprise Assets | 72 | 4 | Enterprise-wide platforms |

Per-asset enrichment from `AssetDetails.csv`:

| Field | Coverage |
|-------|----------|
| AssetDescription | **100%** (1,992/1,992) |
| ChallengeDescription | **93.5%** (1,862/1,992) |
| OutcomeDescription | **93.6%** (1,865/1,992) |
| Links | Variable — Demo URLs, Stage 0 docs, Job Aids |
| IsGenAI flag | 100% |

### 2.4 Data Quality Issues

**HTML Content:** The `Content` fields across all satellites contain rich HTML with `<p>`, `<ul>`, `<li>`, `<a>`, `<strong>`, and `<br>` tags. This required stripping for clean text summaries.

**Mojibake:** Several solution records contain double-encoded UTF-8 text (Latin-1 and Windows-1252 artifacts). Common patterns:

| Raw Text | Decoded |
|----------|---------|
| `â€™` | `'` (smart apostrophe) |
| `â€"` | `—` (em dash) |
| `â€œ` / `â€\x9d` | `"` / `"` (smart quotes) |
| `Ã©` | `é` |

These are systematically fixed during summary generation using pattern-based decoding in `html_utils.py`.

**KX Document Links:** Embedded within HTML `<a>` tags across satellite CSVs, linking to `kxdocuments.accenture.com/contribution/{uuid}`. These are internal knowledge documents (Stage 0 decks, asset catalogs, research). Approximately **235 links across 59 solutions** (~40% coverage). They are stripped from summary text (noise for vector search) but preserved in response JSONs.

### 2.5 Relationship Between Solutions and Standard Approaches

Solutions and Standard Approaches exist as **separate, independent entities** in the data. There is no explicit mapping table linking them. The relationship is implicit, based on domain knowledge of which delivery methodology (SA) is typically used to deliver which business offering (Solution).

**What SAs represent:** A Standard Approach describes a delivery methodology e.g., the phases, stages, and methods for executing a type of engagement. For example, the "SAP Core" SA describes the Discover & Envision, Design & Implement, and Run & Evolve phases with 60 methods in Design & Implement.

**What Solutions represent:** A Solution describes a business offering e.g., the industry context, tools, platforms, and assets that support a specific transformation. For example, "Energy Enterprise Transformation on SAP Technologies" describes how energy companies can modernize their SAP landscape with specific assets like myConcerto, GenWizard, and Process Value Explorer.

**The relationship is many-to-many.** Multiple solutions can be delivered using the same SA, and some solutions could conceivably be delivered using different SAs. From the evaluation test cases, the mappings observed include:

| Standard Approach | Solutions | Relationship Type |
|-------------------|-----------|-------------------|
| SAP Core | Energy SAP, Utilities SAP, Mining SAP, Retail SAP, Chemicals SAP, Life Sciences SAP, Industrial SAP, Comms/Media SAP | **1 SA → 8+ industry variants** |
| Art of Reinvention | Frontline Workforce, Accelerate Clinical, Talent Transformation, HR Transformation, Marketing Content | **1 SA → multiple functional domains** |
| Journey Reinvented Operations | Autonomous Fulfillment, Banking Operations, Insurance Underwriting, Payments, Supply Chain | **1 SA → multiple industry operations** |
| Cost Productivity Reinvention | Cost Productivity, Indirect Spend Management | **1 SA → 2 related offerings** |
| Data Platform Modernization | Data Services | **1 SA → 1 solution** |
| Generative AI Agent Delivery | Advanced AI | **1 SA → 1 solution** |

This many-to-many relationship is precisely why Phase 3 is needed: the SA alone doesn't tell you which specific solution — and therefore which specific assets, tools, and industry accelerators — are relevant to the user's query.

**Example:** Two users both matched to the "SAP Core" SA:
- User A: *"We need to transform our SAP ERP systems for our energy operations, focusing on upstream oil & gas and cloud migration"* → should get **Energy Enterprise Transformation on SAP Technologies** (with assets like myConcerto for Upstream, LNG Solutions, Command Control Centre)
- User B: *"We need SAP ERP implementation for our chemicals manufacturing and process industry operations"* → should get **Chemicals Enterprise Transformation on SAP Technologies** (with assets like Chemicals Industry Blueprint, Process Safety assets)

The SA plan steps would be identical for both but the supporting solution, assets, and KX documents are completely different.

## 3. How This Data Enhances Method One

Method One's current output after two-phase retrieval is a set of SA plan steps:

```json
{
  "selected_sa": "sap-core",
  "sa_plan": [
    {"phase": "Phase 1: Design & Implement", "stepNumber": 1, "stepName": "Define Architecture Blueprint", "stepDescription": "..."},
    {"phase": "Phase 1: Design & Implement", "stepNumber": 2, "stepName": "Design Architecture for SAP Core", "stepDescription": "..."}
  ]
}
```

This tells the user *how* to execute but not *what tools to use*. The solution data fills this gap:

| SA Plan Provides | Solution + Assets Provide |
|------------------|--------------------------|
| Step-by-step methodology | Pre-built tools for each phase of delivery |
| "What to do" | "What to use" |
| Generic across industries | Industry-specific accelerators |
| Process guidance | Platform links (SynOps, GenWizard, etc.) |
| Abstract deliverables | Concrete assessments, benchmarks, value cases |
| No pre-reading material | Stage 0 decks and research via KX links |

**Concrete example:** For the query *"We need to transform our SAP ERP systems for our energy operations"*, the current system returns the SAP Core SA plan with steps like "Define Architecture Blueprint" and "Configure Packaged Software." With Phase 3, the user also receives:

- **Solution:** Energy Enterprise Transformation on SAP Technologies
- **24 assets** grouped by category:
  - **Foundation Assets (6):** Capability Assessment Model for Energy, Enterprise Technology Blueprint for Energy, CDI Benchmark Navigator, Process Value Explorer, Green Software Navigator, EVI Value Case
  - **Delivery Platforms (5):** GenWizard for SAP, myConcerto for Upstream, myConcerto, Workday Transformation tools
  - **Solution Specific Assets (11):** SAP S/4HANA Cloud for Upstream, LNG Solutions, Command Control Centre, OFES Client Scenarios, etc.
  - **Enterprise Assets (2):** Cross-cutting enterprise platforms
- **Deep link** to the full solution in the Reinvention Console
- **KX documents** linking to Stage 0 decks and research materials

Each asset includes a description, the client challenge it addresses, expected outcomes, and direct links (Demo URLs, Stage 0 documents).

---

## 4. Implementation

### 4.1 Summary Generation

**File:** `summary_generator.py`

**Purpose:** Generate one rich text summary per solution (147 total) optimized for vector store ingestion and semantic search.

**Why this structure?** The summary must serve two masters:
1. **Vector search recall** — The text must contain the differentiating terms (industry names, technology names, business challenges) that help the embedding model distinguish between similar solutions.
2. **LLM selection context** — When candidates are presented to the LLM for final selection, the summary must contain enough context for the LLM to reason about fit.

**Summary format:**

```
Solution: Advanced AI

BUSINESS CONTEXT & EXECUTIVE CHALLENGES:
Advanced AI is the #1 driver of reinvention today. While the technology
holds immense promise for reinventing various facets of our enterprise,
navigating this transformative journey poses significant challenges...

SOLUTION OVERVIEW & BENEFITS:
As AI becomes more human-like, especially with the advent of advanced AI,
it's unleashing new levels of productivity and creativity...

UNIQUE VALUE PROPOSITION:
Accenture has identified the key AI value levers in every industry. We are
uniquely positioned to help clients fundamentally transform with advanced AI...

IMPLEMENTATION CAPABILITIES:
Accenture helps clients build their advanced AI capability from upfront
planning and experimentation to capturing value and driving scale...

KEY ASSETS & TOOLS:
- AI Refinery: AI Refinery is a framework that enables clients to convert
  raw AI technologies and tools into scaled, enterprise AI systems...
- Aspire - Connectors & Content Preparation for Generative AI: The Aspire
  platform is a content ingestion and content processing platform...
- AI Navigator: AI Navigator is Accenture's AI platform driving enterprise
  transformation...
```

**Design decisions:**

1. **Section ordering:** Business context first (the "why"), then solution overview (the "what"), USP (the "how we're different"), implementation (the "how"), and assets (the "with what"). This front-loads the terms most likely to differentiate solutions in vector space.

2. **Section length limits:** Each narrative section is capped at 3,000 characters; the assets section at 1,500 characters. Total summary targets ~2,000-3,000 tokens — large enough for rich context but small enough that EM's chunking produces coherent chunks.

3. **KX link stripping:** Links to `kxdocuments.accenture.com` are removed from summary text. These URLs are noise for the embedding model — they don't contain semantic content and would dilute the vector representation. They are preserved separately in the response JSON (see Section 4.2).

4. **Asset inclusion in summaries:** The top assets (prioritized by those with descriptions) are appended as a "KEY ASSETS & TOOLS" section. This is critical for queries that mention specific tools (e.g., "GenWizard", "myConcerto", "AI Refinery") — without these terms in the summary, the vector search would miss solutions that are primarily identified by their tooling.

5. **HTML cleaning and mojibake fixing:** All HTML tags are stripped, entities unescaped, and double-encoded UTF-8 patterns are fixed. Sentence-boundary truncation ensures clean cuts when sections exceed length limits.

6. **Slug derivation:** Solution names are converted to URL-friendly slugs (`EntityName` → lowercase, spaces to hyphens, special characters removed). For example: `"Energy Enterprise Transformation on SAP Technologies"` → `energy-enterprise-transformation-on-sap-technologies`. These slugs serve as `source_id` in EM and as filenames for both summary TXTs and response JSONs.

### 4.2 Solution Response JSON

**File:** `solution_response_generator.py`

**Purpose:** Pre-build one JSON response file per solution (147 total) containing everything the frontend needs to render a "Recommended Solution & Assets" panel. At runtime, loading the response is a file read (no API calls, no database queries).

**Why pre-build?** The asset data comes from multiple CSV sources that need joining, deduplication, and enrichment. Doing this at query time would add latency and complexity. Since the solution catalog changes infrequently, pre-building is the currently the right trade-off.

**Example response structure** (abbreviated):

```json
{
  "slug": "energy-enterprise-transformation-on-sap-technologies",
  "name": "Energy Enterprise Transformation on SAP Technologies",
  "uid": "2d6b0972-bc69-499b-8bf6-a74cc1c2320b",
  "description": "Accenture accelerates project delivery by investing more than $25M annually...",
  "narrative": {
    "business_context": "In an era marked by increased competition...",
    "solution_overview": "Energy companies simultaneously strive to strike a balance...",
    "unique_value_proposition": "Accenture has been a leader in the Energy in SAP S/4HANA...",
    "implementation_capabilities": "The solution includes: Discover & Envision for a strategic vision..."
  },
  "journey_title": "Re-platform and Enable Intelligent Enterprise Asset-led Journey",
  "deep_link": "https://reinventionconsole.accenture.com/new/briefcase/2d6b0972-bc69-499b-8bf6-a74cc1c2320b/preview-briefcase?mode=reader",
  "assets": {
    "foundation_assets": [
      {
        "name": "Capability Assessment Model for Energy",
        "sub_category": "Assessments",
        "description": "A Capability Assessment Model (CAM) serves as an effective indicator of robustness...",
        "challenge": "How to gain insights for process prioritization...",
        "outcome": "Process Diagnostics and Maturity assessments...",
        "links": {
          "CAM Downstream": "https://bpmnavigator.accenture.com/pages/cams.aspx?SegmentId=223",
          "CAM Upstream": "https://bpmnavigator.accenture.com/pages/cams.aspx?SegmentId=179"
        },
        "is_genai": false
      }
    ],
    "delivery_platforms": [...],
    "solution_specific_assets": [...],
    "enterprise_assets": [...]
  },
  "asset_summary": {
    "total_assets": 24,
    "by_category": {
      "Foundation Assets": 6,
      "Delivery Platforms": 5,
      "Solution Specific Assets": 11,
      "Enterprise Assets": 2
    }
  },
  "kx_documents": [
    {
      "title": "Energy Enterprise Transformation Stage 0",
      "url": "https://kxdocuments.accenture.com/contribution/...",
      "source": "STSolutionNarrative"
    }
  ]
}
```

**Design decisions:**

1. **Asset grouping by root category:** The four root categories (Foundation Assets, Delivery Platforms, Solution Specific Assets, Enterprise Assets) provide a natural grouping for frontend rendering. Each category serves a different purpose:
   - **Foundation Assets** — Pre-engagement tools: assessments, value cases, benchmarks
   - **Delivery Platforms** — Core platforms used during delivery: GenWizard, SynOps, myConcerto
   - **Solution Specific Assets** — Industry/domain-specific tools and accelerators
   - **Enterprise Assets** — Cross-cutting enterprise platforms

2. **Challenge/Outcome per asset:** Each asset includes the client challenge it addresses and the expected outcome. This enables the frontend to render rich asset cards that communicate value, not just names. Coverage is 93.5%+ for both fields.

3. **GenAI flag:** The `is_genai` boolean allows the frontend to highlight AI-powered assets.

4. **KX documents as a separate array:** KX links are extracted from satellite CSV HTML content (not from asset data) and deduplicated by URL. They're kept separate from assets because they serve a different purpose e.g., pre-reading material rather than delivery tools.

5. **Deep link with base URL expansion:** The raw CSV contains a template like `{0}/new/briefcase/{uid}/preview-briefcase?mode=reader`. The generator expands `{0}` to the configured console base URL, producing a ready-to-use link.

6. **Narrative sections preserved:** The full narrative text (business context, overview, USP, implementation) is included in the response JSON for optional frontend rendering or to be leveraged in IH. This is the same text used in summaries but without truncation or asset appendage.

### 4.3 Ingestion

**File:** `em_ingestor.py`

**Purpose:** Ingest the 147 solution summary TXT files into Enterprise Memory via `POST /v1/ingestions`.

**Process:**
1. For each summary TXT file, POST it as a file upload to the EM ingestion endpoint
2. Set `source_id` to the solution slug. This is critical because the retrieval API returns `source_id` on each chunk, allowing us to map chunks back to solutions

**EM configuration:**
- **Tenant:** `em_methodone`
- **Classification context:** `policy`
- **Embedding model:** Cohere multilingual-v3 (managed by EM).
- **Search type:** Hybrid (semantic + BM25 via Reciprocal Rank Fusion)

**Example ingestion call:**

```
POST /riai/enterprise-memory/v1/ingestions
Headers:
  Authorization: Bearer <JWT>
  tenant-id: em_methodone
  classification-context: policy
  language: en
Body (multipart/form-data):
  files: energy-enterprise-transformation-on-sap-technologies.txt
  source_id: energy-enterprise-transformation-on-sap-technologies
```

All 147 solutions were successfully ingested. EM chunks each summary into segments internally (chunking strategy is managed by EM, not configurable per-tenant) and stores both the chunk text embeddings and BM25 index.

### 4.4 End-to-End Pipeline

The full Phase 3 pipeline in `solution_selection_service.py` executes three sub-phases:

```
User Query + Selected SA
         │
         ▼
┌─────────────────────────┐
│ Phase 3a: Vector Search │  POST /v1/retrieval → top-30 chunks
│ (build_search_query)    │  Deduplicate by source_id → top-5 candidates
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│ Phase 3b: LLM Selection │  Load solution summaries for top-5
│ (call_llm)              │  LLM selects best match or "none"
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐
│ Phase 3c: Response Load │  Read pre-built JSON from disk
│ (load_response_json)    │  Return assets, KX docs, metadata
└─────────────────────────┘
```

**Phase 3a — Vector Search:**

The search query is built from the user's original query. A key finding during evaluation was that appending SA context to the search query *hurts* recall for confusable solutions. For example, appending "sap core" to an energy SAP query boosts all SAP industry variants equally, burying the industry-specific match. The SA context is deliberately reserved for the LLM selection phase where reasoning matters.

For short queries (<40 characters), the SA display name is appended as a lightweight fallback to add domain context.

```python
# Long query: use as-is (industry terms are the differentiating signal)
"We need to transform our SAP ERP systems for our energy operations"
→ search query: "We need to transform our SAP ERP systems for our energy operations"

# Short query: append SA name for context
"SAP migration"
→ search query: "SAP migration SAP Core"
```

EM returns up to 30 chunks ranked by hybrid similarity. Chunks are deduplicated by `source_id` (solution slug), keeping the highest similarity score per solution, then the top 5 unique solutions are selected as candidates.

**Phase 3b — LLM Selection:**

The top-5 candidate solution summaries are loaded from disk and presented to the LLM alongside the user query and SA summary:

```
System: You are a solutions expert. Given a client request, the selected
Standard Approach, and candidate Solutions, select the single best-matching
Solution. Reply with ONLY the slug, or "none".

User:
## Client Request
We need to transform our SAP ERP systems for our energy operations,
focusing on upstream oil & gas and cloud migration

## Selected Standard Approach
Standard Approach: SAP Core
SAP Core standard approach is the way to deliver traditional and compressed
transformation programs...

## Candidate Solutions
### energy-enterprise-transformation-on-sap-technologies
Solution: Energy Enterprise Transformation on SAP Technologies
BUSINESS CONTEXT & EXECUTIVE CHALLENGES: In an era marked by increased
competition, greater complexity, and shrinking profit margins, energy
companies are under more pressure than ever...

### utilities-enterprise-transformation-on-sap-technologies
Solution: Utilities Enterprise Transformation on SAP Technologies
...

Reply with ONLY the slug of the best match, or "none".
```

The LLM (GPT-4o, temperature 0.0) returns a single slug. The SA context is included here — not in vector search — because the LLM can reason about methodology fit, while the embedding model cannot.

**Phase 3c — Response Loading:**

If the LLM selects a valid slug, the pre-built response JSON is loaded from `output/solution_responses/{slug}.json`. This is a simple file read with no additional processing.

## 5. Evaluation

### 5.1 Framework

The evaluation framework (`eval_solution_retrieval.py`) tests three scenarios:

1. **Single-Match (25 cases):** Each query has exactly one correct solution. Tests both vector retrieval recall and LLM selection accuracy.
2. **Ambiguous (7 cases):** Queries where multiple solutions are acceptable. Tests whether the system surfaces relevant alternatives.
3. **No-Match (5 cases):** Queries where no solution in the catalog is a good fit. Tests whether the LLM correctly rejects all candidates.

Test cases were hand-crafted using known SA → solution relationships and designed to stress confusable pairs (e.g., 6 different SAP industry variants that share similar terminology).

### 5.2 Results

#### Phase 1 — Vector Retrieval (Baseline)

| Metric | Value |
|--------|-------|
| Recall@1 | 64.0% (16/25) |
| Recall@3 | 88.0% (22/25) |
| Recall@5 | 88.0% (22/25) |
| MRR | 0.770 |

The vector search correctly surfaces the expected solution within the top 5 for 88% of queries. The jump from Recall@1 (64%) to Recall@3 (88%) confirms the value of the LLM re-ranking phase — many correct solutions are present in the candidate set but not at rank 1.

#### Phase 3 — LLM Selection (Two-Phase)

| Metric | Value |
|--------|-------|
| LLM Accuracy | **84.0%** (21/25) |
| Candidate Presence Rate | 88.0% (22/25) |
| LLM Accuracy When Present | **95.5%** (21/22) |

When the correct solution is in the top-5 candidates, the LLM selects it **95.5%** of the time. The overall accuracy gap (84% vs 95.5%) is entirely due to vector retrieval misses — cases where the correct solution didn't surface in the top 5.

#### Ambiguous Queries

| Metric | Value |
|--------|-------|
| Coverage@5 | 57.1% |
| Any Hit Rate | 85.7% |
| LLM Hit Rate | 57.1% |

For queries with multiple valid solutions, the system finds at least one valid solution in the top 5 for 85.7% of queries.

#### No-Match Queries

| Metric | Value |
|--------|-------|
| LLM Rejection Rate | **100%** (5/5) |

The LLM correctly rejected all 5 queries where no solution was a good fit, returning "none" rather than forcing an incorrect selection. This is important for production — false positives are worse than missing a match.

### 5.3 Per-Query Analysis of Failures

The 4 failures break down into two categories:

**Vector Retrieval Misses (3 cases):**

| Query | Expected Solution | Rank | Issue |
|-------|-------------------|------|-------|
| Retail SAP S/4HANA | retail-enterprise-transformation-on-sap-technologies | 7 | Consumer goods variant ranked higher; "retail" appears in both |
| Cost productivity | cost-productivity-reinvention | 10 | Generic query terms match many solutions equally |
| Generative AI scaling | advanced-ai | 6 | "Advanced AI" solution name doesn't match "generative AI" query terms well |

These are cases where the correct solution exists but falls outside the top-5 candidate window. Increasing `CANDIDATE_LIMIT` from 5 to 7 would capture the retail SAP and advanced-ai cases.

**LLM Selection Error (1 case):**

| Query | Expected | LLM Selected | Rank |
|-------|----------|-------------|------|
| Talent transformation | talent-transformation | art-of-reinvention | 3 |

The correct solution was rank 3 (present in candidates), but the LLM chose `art-of-reinvention` — a related but broader solution. This is a genuine ambiguity: talent transformation queries could validly map to either the specific "Talent Transformation" solution or the broader "Art of Reinvention" suite.

### 5.5 Conclusions

1. **The two-phase approach (vector + LLM) significantly outperforms vector-only retrieval.** Recall@1 of 64% becomes 84% accuracy after LLM selection — a 20 percentage point improvement from LLM re-ranking alone.

2. **When the correct solution is in the candidate set, the LLM is highly reliable (95.5%).** The bottleneck is vector retrieval recall, not LLM reasoning.

3. **The system correctly rejects non-matching queries 100% of the time.** This is critical for production where false positives erode user trust.

4. **Confusable solutions (e.g., SAP industry variants) are the hardest case.** Solutions that share 80%+ of their content but differ only by industry terms are challenging for embedding models. The query-first approach (not diluting with SA context) helps, but some edge cases remain.

5. **84% accuracy across 25 diverse queries is a strong baseline** for a spike implementation. The remaining failures are well-understood and addressable (increased candidate window, prompt tuning).
