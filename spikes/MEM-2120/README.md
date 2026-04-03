# MEM-2120: Solution & Asset Enrichment for Method One Journeys

## Overview

This spike adds a **Phase 3** to the Method One two-phase retrieval pipeline. After Phase 1 (vector search) and Phase 2 (LLM SA selection) identify the correct Standard Approach, Phase 3 retrieves the most relevant **Solution** from Enterprise Memory and returns its linked **Assets**, **KX documents**, and **metadata**.

The goal: transform Method One from a process guide ("how to execute") into a delivery toolkit ("what to use"), tailored to the user's industry and context.

---

## Table of Contents

1. [Data Sources](#1-data-sources)
   - [Master Solution List](#11-master-solution-list)
   - [Satellite CSVs (Narrative Content)](#12-satellite-csvs-narrative-content)
   - [Asset Mapping CSVs](#13-asset-mapping-csvs)
   - [Unused Satellite CSVs](#14-unused-satellite-csvs)
   - [Consumer Matrix](#15-consumer-matrix)
2. [Summary Generation](#2-summary-generation)
3. [Solution Response JSON Generation](#3-solution-response-json-generation)
4. [Script Descriptions](#4-script-descriptions)
5. [How to Run](#5-how-to-run)
6. [Implementation Plan](#6-implementation-plan)

---

## 1. Data Sources

All raw data is exported from the Reinvention Console's production views.

### 1.1 Master Solution List

**File:** `data/Solutions/Prod_vw_ProdReadyST_20260302_1558.csv`
**Rows:** 147
**Role:** Defines the universe of production-ready solutions. Each row is one solution.

| Column | Description |
|--------|-------------|
| `UId` | Solution UUID — primary key used to join with all satellite CSVs |
| `EntityName` | Human-readable solution name (e.g., "Energy Enterprise Transformation on SAP Technologies") |
| `ElementName` | Always "ProdReadyST" for this view |
| `UniqueUId` | Secondary unique identifier |
| `Title` | Solution title (typically same as EntityName) |
| `Description` | Short description (HTML) |
| `Content` | Extended description (HTML) |
| `LastModifiedDate` | Last update timestamp |
| `DeepLink` | URL template: `{0}/new/briefcase/{uid}/preview-briefcase?mode=reader` — `{0}` is replaced with the Console base URL at build time |

**Example rows:**

| EntityName | LastModifiedDate |
|------------|-----------------|
| Accelerate Clinical Solution | 2025-01-28 |
| Advanced AI | 2025-11-13 |
| Energy Enterprise Transformation on SAP Technologies | 2025-10-21 |

### 1.2 Satellite CSVs (Narrative Content)

Four satellite CSVs provide the narrative content used to build solution summaries. All share the same 9-column schema as the master CSV (`UId`, `EntityName`, `ElementName`, `UniqueUId`, `Title`, `Description`, `Content`, `LastModifiedDate`, `DeepLink`). They are joined to the master list via `UId`.

#### STSolutionNarrative

**File:** `data/Solutions/Prod_vw_STSolutionNarrative_20260302_1631.csv`
**Rows:** 599 (multiple rows per solution; first row per UId is used)
**Coverage:** 147/147 (100%)

Business context, value propositions, and quantified benefits. This is the richest narrative source. The `Description` field contains the overview, and `Content` contains the detailed narrative with market data, statistics, and benefit claims.

**Why included:** Provides the core "what is this solution and why does it matter" signal. Contains the terms most likely to match user queries about business challenges and transformation goals.

#### STCSuite

**File:** `data/Solutions/Prod_vw_STCSuite_20260302_1600.csv`
**Rows:** 1,992 (multiple rows per solution; first row per UId is used)
**Coverage:** 147/147 (100%)

Executive-level challenges and industry pain points. Written from the C-suite perspective, focusing on strategic imperatives and market pressures.

**Why included:** Provides the "why" behind each solution — the executive-level problems that drive adoption. Matches queries framed as business challenges (e.g., "We need to reduce costs and improve operational productivity").

#### STUSP

**File:** `data/Solutions/Prod_vw_STUSP_20260302_1634.csv`
**Rows:** 8,438 (multiple rows per solution; first row per UId is used)
**Coverage:** 146/147 (99.3% — missing: "Generative AI (Greater China)")

Competitive positioning and differentiation. Contains what makes each solution unique compared to alternatives — unique partnerships, proprietary assets, market leadership claims.

**Why included:** Critical for distinguishing between similar solutions. For example, the USP section is what differentiates "Energy Enterprise Transformation on SAP Technologies" (26 live SAP clients in Energy, co-development partnership with SAP) from "Utilities Enterprise Transformation on SAP Technologies" (smart grid, distribution network optimization).

#### STSolutionComponents

**File:** `data/Solutions/Prod_vw_STSolutionComponents_20260302_1638.csv`
**Rows:** 146 (one row per solution)
**Coverage:** 146/147 (99.3% — missing: "Generative AI (Greater China)")

Technical capabilities and implementation details. Contains technology-specific terms (SAP S/4HANA, myConcerto, GenWizard, Oracle Fusion) and implementation methodology descriptions.

**Why included:** Matches technical queries that mention specific platforms or implementation approaches. Without these terms, queries like "We need myConcerto for upstream oil and gas" would miss the Energy SAP solution.

### 1.3 Asset Mapping CSVs

Three CSVs provide the asset data. These live in `data/Asset Journey-Solution Mapping/`.

#### SolutionComponent.csv

**File:** `data/Asset Journey-Solution Mapping/SolutionComponent.csv`
**Rows:** 2,219
**Role:** Junction table mapping solutions to assets with category hierarchy.

| Column | Description |
|--------|-------------|
| `BriefcaseUId` | Solution UUID (joins to ProdReadyST.UId) |
| `BriefcaseName` | Solution name |
| `JourneyTitle` | Asset journey name (e.g., "Re-platform and Enable Intelligent Enterprise Asset-led Journey") |
| `AssetRootCategoryUId` | Root category UUID |
| `AssetRootCategoryName` | One of 4 categories: Foundation Assets, Enterprise Assets, Solution Specific Assets, Delivery Platforms |
| `AssetSubCategoryUId` | Sub-category UUID |
| `AssetSubCategoryName` | Sub-category name (e.g., "Assessments", "Data/AI", "BPM") — 30 unique values |
| `AssetUId` | Asset UUID |
| `AssetName` | Asset name (e.g., "GenWizard for SAP", "AI Refinery") |
| `Is_SolutionComponent_view_Enabled` | Boolean — whether asset appears in the Console view |

**Key stats:** 668 unique assets across 169 solutions (includes 22 non-ProdReady solutions). All 147 ProdReady solutions have at least one asset.

**Example rows:**

| BriefcaseName | AssetRootCategoryName | AssetSubCategoryName | AssetName |
|---------------|----------------------|---------------------|-----------|
| Indirect Spend Management | Foundation Assets | Assessments | Responsible Procurement Diagnostic |
| Indirect Spend Management | Foundation Assets | Data & Benchmarks | SC&O Benchmarks Console |
| Energy Enterprise Transformation on SAP Technologies | Delivery Platforms | GenWizard | GenWizard for SAP |

#### AssetDetails.csv

**File:** `data/Asset Journey-Solution Mapping/AssetDetails.csv`
**Rows:** 11,765
**Role:** Per-asset enrichment data — descriptions, challenges, outcomes, and links.

| Column | Description |
|--------|-------------|
| `BriefcaseUId` | Solution UUID |
| `BriefcaseName` | Solution name |
| `AssetUId` | Asset UUID (joins to SolutionComponent.AssetUId) |
| `AssetName` | Asset name |
| `IsGenAI` | Boolean — whether the asset is GenAI-powered |
| `AssetDescription` | What the asset does (100% coverage) |
| `ChallengeDescription` | Client challenge addressed (93.5% coverage) |
| `OutcomeDescription` | Expected outcomes (93.6% coverage) |
| `Links` | Newline-delimited `Label:URL` pairs (Demo URLs, Stage 0 docs, Job Aids) |

**Example:**

| AssetName | IsGenAI | AssetDescription (truncated) | Links |
|-----------|---------|------------------------------|-------|
| AI Refinery | True | AI Refinery is a framework that enables clients to convert raw AI technologies... | AI Refinery Stage 0:https://kxdocuments.accenture.com/contribution/6d60f384-... |
| BPM Navigator | False | BPM Navigator is an online platform that serves as a single source of truth... | Demo:https://mediaexchange.accenture.com/... |

#### Solutions Asset & Platform Element Description.csv

**File:** `data/Asset Journey-Solution Mapping/Solutions Asset & Platform Element Description.csv`
**Rows:** 796
**Role:** Solution-level overview descriptions for the "Assets and Platforms" section.

| Column | Description |
|--------|-------------|
| `SolutionTabletUId` | Solution UUID |
| `SolutionName` | Solution name |
| `BriefcaseElementCustomUId` | Element UUID |
| `Type` | `AssetsandPlatforms_Description` (overview) or `AssetsandPlatforms_SubDescription` (individual asset highlight) |
| `Value` | HTML content |
| `DisplayOrderId` | Sort order |
| `UserUpdatedLastDate` | Last update date |

Only rows with `Type == "AssetsandPlatforms_Description"` are used — these provide the top-level `description` field in the response JSON.

### 1.4 Unused Satellite CSVs

15 of the 20 satellite CSVs in `data/Solutions/` are not consumed:

| CSV | Reason for Exclusion |
|-----|---------------------|
| STBusiness Process Management | Sparse coverage, highly structured |
| STClientJourney | Generic templated stages, nearly identical across solutions |
| STClientStoriesPresentations | Case study references — not query-relevant |
| STCustom | Custom/freeform content — inconsistent |
| STData | Structured data references — poor for embedding |
| STEcoSystem | Partnership/alliance data — not query-relevant |
| STExperts | People/expertise data — not query-relevant |
| STInnovation | Sparse, niche topics |
| STLearning | Supplementary learning content |
| STMethods | Method One method references — redundant with SA data |
| STSolutionArchitecture | Architecture diagrams/descriptions — sparse |
| STSustainability | Sparse, niche topics |
| STTalentChange | Talent management content — low differentiating value |
| STThoughtLeadership | Research/publication references — supplementary |
| ST360 | Structured KPI lists — poor for embedding |

### 1.5 Consumer Matrix

| CSV File | `summary_generator.py` | `solution_response_generator.py` |
|----------|:----------------------:|:--------------------------------:|
| ProdReadyST (master) | Yes — master loop | Yes — master loop |
| STSolutionNarrative | Yes — SOLUTION OVERVIEW section | Yes — narrative.solution_overview + KX links |
| STCSuite | Yes — BUSINESS CONTEXT section | Yes — narrative.business_context + KX links |
| STUSP | Yes — UNIQUE VALUE PROP section | Yes — narrative.unique_value_proposition + KX links |
| STSolutionComponents | Yes — IMPLEMENTATION section | Yes — narrative.implementation_capabilities + KX links |
| SolutionComponent.csv | Yes — asset names for KEY ASSETS | Yes — categorized asset tree |
| AssetDetails.csv | Yes — asset descriptions for KEY ASSETS | Yes — full asset detail objects |
| Asset & Platform Element Description.csv | No | Yes — top-level `description` field |

---

## 2. Summary Generation

**Script:** `summary_generator.py`
**Output:** 147 `.txt` files in `output/summaries/`

Each summary is optimized for two purposes:
1. **Vector search recall** — Contains the differentiating terms (industry names, technology names, business challenges) that help the embedding model distinguish between similar solutions.
2. **LLM selection context** — Contains enough narrative for the LLM to reason about fit when comparing candidates.

### Structure

```
Solution: Energy Enterprise Transformation on SAP Technologies

BUSINESS CONTEXT & EXECUTIVE CHALLENGES:
In an era marked by increased competition, greater complexity, and shrinking
profit margins, energy companies are under more pressure than ever to undergo
transformation...

SOLUTION OVERVIEW & BENEFITS:
Energy companies simultaneously strive to strike a balance between Growth and
Profitability in existing portfolios and Growth in new energies...

UNIQUE VALUE PROPOSITION:
Accenture has been a leader in the Energy in SAP S/4HANA implementation with
26 already live SAP clients in Energy on SAP S/4HANA...

IMPLEMENTATION CAPABILITIES:
The solution includes: Discover & Envision for a strategic vision and roadmap,
Realize a Digital Core with SAP for a robust, cloud-first architecture...

KEY ASSETS & TOOLS:
- GenWizard for SAP: GenWizard for SAP is an Accenture-developed AI-powered tool
  designed to accelerate development timelines...
- myConcerto for Upstream: Accenture myConcerto Upstream Direct is a packaged
  S/4HANA deployment solution for an upstream oil and gas operator...
- Process Value Explorer: Identify, track, and optimize business value across
  your transformation journey...
```

### Construction steps

1. **Load** the 147 solutions from ProdReadyST
2. **Load** each satellite CSV into a dict keyed by solution UId
3. **Load** asset names + descriptions by joining SolutionComponent with AssetDetails on `(BriefcaseUId, AssetUId)`
4. **For each solution:**
   - Derive slug from EntityName (e.g., `"Energy Enterprise Transformation on SAP Technologies"` → `energy-enterprise-transformation-on-sap-technologies`)
   - For each satellite: extract `Description` + `Content`, strip HTML tags, fix mojibake (double-encoded UTF-8), strip KX links (noise for vector search), truncate at sentence boundary to **3,000 chars**
   - Build assets section: prioritize assets with descriptions (longest first), truncate each description to 200 chars, cap entire section at **1,500 chars**
   - Assemble into structured TXT with 5 sections
5. **Write** to `output/summaries/{slug}.txt`

### Design decisions

| Decision | Rationale |
|----------|-----------|
| **Section ordering:** Business context first, assets last | Front-loads the terms most likely to differentiate solutions in vector space |
| **3,000 char section limit** | 4 sections x 3,000 + assets ≈ ~3,400 tokens — fits well for EM's chunking strategy |
| **KX links stripped** | URLs like `kxdocuments.accenture.com/contribution/{uuid}` are noise for embeddings — they don't contain semantic content |
| **Assets included in summaries** | Critical for queries mentioning specific tools (e.g., "GenWizard", "myConcerto") — without these terms, the vector search would miss solutions identified by their tooling |
| **Mojibake fixing** | Source data contains double-encoded UTF-8 (e.g., `â€™` → `'`, `â€"` → `—`). Fixed systematically in `html_utils.py` |
| **Sentence-boundary truncation** | Clean cuts when sections exceed limits, avoiding mid-word breaks |

---

## 3. Solution Response JSON Generation

**Script:** `solution_response_generator.py`
**Output:** 147 `.json` files in `output/solution_responses/`

Each JSON is a pre-built runtime response containing everything needed to render a "Recommended Solution & Assets" panel. Pre-building avoids runtime joins across multiple CSVs.

### Structure

```json
{
  "slug": "energy-enterprise-transformation-on-sap-technologies",
  "name": "Energy Enterprise Transformation on SAP Technologies",
  "uid": "2d6b0972-bc69-499b-8bf6-a74cc1c2320b",
  "description": "Accenture accelerates project delivery by investing more than $25M annually...",
  "narrative": {
    "business_context": "In an era marked by increased competition...",
    "solution_overview": "Energy companies simultaneously strive...",
    "unique_value_proposition": "Accenture has been a leader in Energy...",
    "implementation_capabilities": "The solution includes: Discover & Envision..."
  },
  "journey_title": "Re-platform and Enable Intelligent Enterprise Asset-led Journey",
  "deep_link": "https://reinventionconsole.accenture.com/new/briefcase/{uid}/preview-briefcase?mode=reader",
  "assets": {
    "foundation_assets": [
      {
        "name": "Capability Assessment Model for Energy",
        "sub_category": "Assessments",
        "description": "A Capability Assessment Model (CAM) serves as an effective indicator...",
        "challenge": "How to gain insights for process prioritization...",
        "outcome": "Process Diagnostics and Maturity assessments...",
        "links": {
          "CAM Downstream": "https://bpmnavigator.accenture.com/pages/cams.aspx?SegmentId=223",
          "CAM Upstream": "https://bpmnavigator.accenture.com/pages/cams.aspx?SegmentId=179"
        },
        "is_genai": false
      }
    ],
    "enterprise_assets": [...],
    "solution_specific_assets": [...],
    "delivery_platforms": [...]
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

### Construction steps

1. **Load** the 147 solutions from ProdReadyST
2. **Load** satellite CSVs (same 4 as summary generator)
3. **Load** asset data from three sources:
   - `SolutionComponent.csv` → asset names, UIds, root category, sub-category, journey title
   - `AssetDetails.csv` → descriptions, challenges, outcomes, links (parsed from `Label:URL` format), GenAI flag
   - `Solutions Asset & Platform Element Description.csv` → solution-level overview description (filtered to `Type == "AssetsandPlatforms_Description"`)
4. **For each solution:**
   - Derive slug (same as summary generator)
   - Expand deep link template (`{0}` → Console base URL)
   - Group assets into 4 root categories, each enriched with description, challenge, outcome, links dict, and `is_genai` boolean
   - Build narrative sections from 4 satellites (same cleaning as summaries, without asset appendage)
   - Extract and deduplicate KX links from HTML `<a>` tags across all 4 satellites
   - Compute asset summary counts
5. **Write** to `output/solution_responses/{slug}.json`

### Design decisions

| Decision | Rationale |
|----------|-----------|
| **Pre-built at build time** | Asset data requires joining 3 CSVs with deduplication and enrichment — doing this at query time adds latency and complexity. Solution catalog changes infrequently. |
| **Assets grouped by root category** | Natural grouping for frontend rendering: Foundation (pre-engagement), Delivery Platforms (execution), Solution Specific (industry accelerators), Enterprise (cross-cutting) |
| **Challenge/Outcome per asset** | Enables rich asset cards that communicate value, not just names. 93.5%+ coverage. |
| **GenAI flag** | Allows frontend to highlight AI-powered assets |
| **KX documents separate from assets** | KX links are extracted from satellite HTML, not from asset data — they serve a different purpose (pre-reading material vs. delivery tools) |
| **Deep link expansion** | Raw CSV has `{0}/new/briefcase/...` template — expanded at build time to a ready-to-use URL |
| **Narrative sections included** | Full narrative available for optional frontend rendering or future LLM synthesis |

---

## 4. Script Descriptions

| Script | Purpose |
|--------|---------|
| `config.py` | Central configuration — file paths, environment variables, defaults. Loads from `.env` via dotenv. |
| `html_utils.py` | HTML processing utilities: mojibake fixing (Latin-1 and Windows-1252 double-encoded UTF-8), KX link extraction from `<a>` tags, HTML tag stripping, sentence-boundary text truncation. |
| `summary_generator.py` | Generates 147 solution summary TXT files from 4 satellite CSVs + asset data. Output: `output/summaries/{slug}.txt`. |
| `solution_response_generator.py` | Pre-builds 147 solution response JSON files with categorized assets, KX documents, and metadata. Output: `output/solution_responses/{slug}.json`. |
| `em_ingestor.py` | Ingests summary TXT files into Enterprise Memory via `POST /v1/ingestions`. Sets `source_id` to the solution slug for retrieval mapping. Rate-limited to 1 req/sec. |
| `llm_client.py` | Shared HTTP client for OpenAI-compatible chat completions API. Temperature 0.0, max_tokens 800, 60s timeout. |
| `solution_selection_service.py` | Phase 3 retrieval pipeline: builds search query → calls EM retrieval API → deduplicates chunks to top-5 candidates → builds LLM selection prompt → parses response → loads pre-built response JSON. |
| `eval_solution_retrieval.py` | Evaluation framework with 25 single-match, 7 ambiguous, and 5 no-match test cases. Measures Recall@K, MRR, LLM accuracy, candidate presence rate, and rejection rate. Outputs reports in `output/`. |

---

## 5. How to Run

### Prerequisites

- Python 3.11+
- Access to Enterprise Memory API (dev environment)
- OpenAI API key (for LLM selection)
- EM JWT token (expires every 5 minutes — refresh via Keycloak)

### Setup

```bash
cd spikes/MEM-2120

# Install dependencies
pip install -r requirements.txt

# Create .env from template
cp .env.example .env
# Edit .env with your credentials
```

### Environment Variables

| Variable | Description | Example |
|----------|-------------|---------|
| `LLM_API_KEY` | OpenAI API key | `sk-proj-...` |
| `LLM_API_URL` | OpenAI-compatible API base URL | `https://api.openai.com` |
| `LLM_MODEL` | Model name | `gpt-4o` |
| `EM_BASE_URL` | Enterprise Memory API base URL | `https://devops11.riai-le.accenture.com/riai/enterprise-memory` |
| `EM_TENANT_ID` | EM tenant identifier | `em_methodone` |
| `EM_CLASSIFICATION_CONTEXT` | EM collection/context | `policy` |
| `EM_LANGUAGE` | Language code | `en` |
| `EM_ACCESS_TOKEN` | JWT bearer token (5-min expiry) | `eyJhbG...` |
| `CONSOLE_BASE_URL` | Reinvention Console base URL | `https://reinventionconsole.accenture.com` |

### Running the Pipeline

**Step 1: Generate summaries** (requires `data/` directory with source CSVs)

```bash
python summary_generator.py
# Output: 147 files in output/summaries/
```

**Step 2: Generate response JSONs** (requires `data/` directory)

```bash
python solution_response_generator.py
# Output: 147 files in output/solution_responses/
```

**Step 3: Ingest into Enterprise Memory** (requires EM access + fresh JWT)

```bash
# Ingest all 147 solutions
python em_ingestor.py --all

# Ingest a subset for testing
python em_ingestor.py --test
```

**Step 4: Test retrieval** (requires EM + OpenAI access)

```bash
python solution_selection_service.py \
  --query "We need to transform our SAP ERP systems for our energy operations" \
  --sa-slug sap-core
```

**Step 5: Run evaluation** (requires EM + OpenAI access + fresh JWT)

```bash
# Two-phase evaluation (vector + LLM)
python eval_solution_retrieval.py --approach two-phase

# Baseline only (vector retrieval)
python eval_solution_retrieval.py --approach baseline

# Both
python eval_solution_retrieval.py --approach all
```

---

## 6. Implementation Plan

This section describes the suggested way on how to integrate the spike's approach into the production Enterprise Memory service, following the same pattern used when MEM-2543 (SA retrieval spike) was implemented into production.

### 6.1 How MEM-2543 Was Integrated (Reference Pattern)

The MEM-2543 spike validated two-phase SA retrieval with 96% accuracy. Its integration into production followed this pattern:

| Spike Artifact | Production Location | What Changed |
|----------------|---------------------|--------------|
| 27 SA summary `.txt` files | `src/.../data/method_one_summaries/` | Copied as-is (baseline/raw format) |
| 27 SA plan `.json` files | `src/.../data/method_one_plans/` | Copied as-is |
| Summary loading logic | `src/.../utils/method_one_summaries.py` | New utility module with in-memory caching (`get_sa_summaries()`, `get_sa_summary(slug)`, `get_sa_plan(slug)`) |
| Phase 2 LLM selection logic | `src/.../services/method_one_selection_service.py` | New service class (`MethodOneSASelectionService`) with `select_sa()`, `_deduplicate_candidates()`, `_build_user_prompt()`, `_parse_llm_response()` |
| Two-phase retrieval flag | `models/retrieval.py` | `method_one_retrieval` boolean on `RetrievalRequest` |
| Response fields | `models/retrieval.py` | `selected_sa` and `sa_plan` fields on `RetrievalResponse` |
| Endpoint integration | `app.py` | Phase 2 called after Phase 1 vector search when `method_one_retrieval=true`, on both cache-hit and cache-miss paths |

### 6.2 MEM-2120 Integration Plan

Following the same pattern, the Phase 3 integration requires:

#### Step 1: Add solution data files

Copy the generated output files into the production data directory:

```
src/reinvention_ai_enterprise_memory/data/
  method_one_summaries/        # existing — 27 SA summaries
  method_one_plans/            # existing — 27 SA plans
  solution_summaries/          # NEW — 147 solution summary .txt files
  solution_responses/          # NEW — 147 solution response .json files
```

**Source:** `spikes/MEM-2120/output/summaries/` → `data/solution_summaries/`
**Source:** `spikes/MEM-2120/output/solution_responses/` → `data/solution_responses/`

#### Step 2: Add solution data loader utility

Create `src/.../utils/solution_data.py` following the pattern of `method_one_summaries.py`:

```python
# Analogous to method_one_summaries.py
_SUMMARIES_DIR = Path(__file__).resolve().parent.parent / "data" / "solution_summaries"
_RESPONSES_DIR = Path(__file__).resolve().parent.parent / "data" / "solution_responses"

def get_solution_summaries() -> dict[str, str]:
    """Return slug -> full summary text, loaded once and cached."""

def get_solution_summary(slug: str) -> str | None:
    """Return summary text for a given solution slug."""

def get_solution_response(slug: str) -> dict | None:
    """Return the pre-built response JSON for a given solution slug."""
```

#### Step 3: Add solution selection service

Create `src/.../services/solution_selection_service.py` following the pattern of `method_one_selection_service.py`:

```python
class SolutionSelectionService:
    """Phase 3: LLM-based solution selection from vector search candidates."""

    @staticmethod
    def _deduplicate_candidates(chunks, top_k) -> list[str]:
        """Deduplicate chunks by source_id, keep top-K unique solution slugs."""

    @staticmethod
    def _build_user_prompt(query, sa_summary, candidate_slugs) -> tuple[str, list[str]]:
        """Build prompt with user query + SA context + candidate solution summaries."""

    @staticmethod
    def _parse_llm_response(raw, valid_slugs) -> str | None:
        """Parse LLM response into a valid slug or None."""

    def select_solution(self, query, sa_slug, sa_summary, chunks, llm_service, llm_model) -> str | None:
        """Select the best solution from retrieval candidates using LLM."""
```

**Key difference from Phase 2:** The LLM prompt includes the SA summary as additional context (line `f"## Selected Standard Approach\n{sa_summary}\n\n"`), whereas Phase 2 does not have upstream context. The search query construction also differs — user query only (no SA terms appended) for vector search, with SA context reserved for the LLM.

#### Step 4: Add EM collection for solution data

Solution summaries need to be ingested into EM under a separate tenant/classification context from the SA data. In the spike, this used:
- **Tenant:** `em_methodone`
- **Classification context:** `policy`

For production, this requires either:
- A separate classification context within the existing tenant, or
- A new tenant dedicated to solution data

The retrieval endpoint will need to make a **second vector search call** against this collection (separate from Phase 1's SA search).

#### Step 5: Update request/response models

In `models/retrieval.py`:

```python
class RetrievalResponse:
    # Existing fields
    selected_sa: str | None
    sa_plan: list[dict] | None
    # New fields
    selected_solution: str | None          # Solution slug
    solution_response: dict | None         # Pre-built response JSON (assets, KX docs, etc.)
```

The `method_one_retrieval` flag can trigger Phase 3 implicitly (no new flag needed — Phase 3 always runs when Phase 2 selects an SA).

#### Step 6: Integrate into app.py

Add Phase 3 after the existing Phase 2 block in both the cache-hit and cache-miss paths:

```python
# After Phase 2 SA selection (existing)
if validated_request.method_one_retrieval and selected_sa:
    # Phase 3: Solution retrieval
    # 1. Make second EM retrieval call against solution collection
    solution_chunks = retrieval_service.retrieve(
        query=search_query,
        tenant_id=SOLUTION_TENANT_ID,
        classification_context=SOLUTION_CONTEXT,
        ...
    )
    # 2. LLM selection with SA context
    solution_service = SolutionSelectionService()
    selected_solution = solution_service.select_solution(
        query=search_query,
        sa_slug=selected_sa,
        sa_summary=get_sa_summary(selected_sa),
        chunks=solution_chunks,
        llm_service=llm_service,
        llm_model=llm_model,
    )
    # 3. Load pre-built response JSON
    if selected_solution:
        solution_response = get_solution_response(selected_solution)
```