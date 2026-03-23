# MEM-2543: SA Retrieval via Enterprise Memory

## What This Spike Is

This spike evaluates whether Enterprise Memory (a Milvus-backed vector database with hybrid search) can effectively match natural-language client engagement descriptions to the correct Standard Approach (SA) from Accenture's Method One methodology.

Method One defines 27 Standard Approaches — pre-defined engagement archetypes like "SAP Core", "Application Managed Services", and "Data Platform Modernization". Each SA sequences a subset of Method One's 361 methods into phases and stages for a specific type of work. SA selection is the entry point to the methodology: selecting the wrong SA means the wrong methods, wrong phases, and wrong guidance downstream.

The core question: **Can Enterprise Memory power accurate SA retrieval when a client describes their need in natural language?**

We tested 6 retrieval configurations across 47 hand-crafted queries and found that a two-phase approach (vector retrieval for candidate recall, then LLM selection for precision) lifts accuracy from 63% to 96%. Raw summaries (concatenated SA descriptions with method names) outperform LLM-generated discriminative summaries in both retrieval and LLM selection phases. Full results are in `eval_report_final.md`.

## How It Works

The spike has two main workflows: a **data processing pipeline** that prepares SA content and ingests it into Enterprise Memory, and an **evaluation framework** that measures retrieval quality across different configurations. A separate **journey plan pipeline** (not part of the evaluation) produces pre-built plan JSONs for frontend consumption once an SA is selected.

The approach:

1. Parse SA and method JSON data from Method One
2. Generate two types of SA summaries (baseline and LLM-discriminative)
3. Ingest both summary types into Enterprise Memory
4. Evaluate retrieval quality using 47 test queries across 6 configurations
5. Apply LLM-based Phase 2 selection to vector search results and measure accuracy

## File Overview

| File | Purpose |
| --- | --- |
| `run_pipeline.py` | Main orchestrator — parsing, summary generation (baseline or discriminative), plan assembly, and EM ingestion |
| `config.py` | Paths, API keys, EM connection settings. Reads from `.env` |
| `llm_client.py` | Shared HTTP client for OpenAI-compatible chat completions API |
| `sa_parser.py` | Parses SA JSON files into `StandardApproach` dataclasses (title, slug, descriptions, phases with methods) |
| `method_parser.py` | Parses method JSON files, extracts `what_is_it` and `why_do_you_need_it` content. Prefers variant-specific descriptions when available |
| `summary_generator.py` | Generates discriminative summaries via gpt-4o with a structured 7-section prompt. Identifies similar SA groups and instructs the LLM to differentiate |
| `plan_assembler.py` | Assembles pre-built journey plan JSONs from SA phase/method structure. Not part of the evaluation — produces data for frontend consumption. No LLM — pure data transformation |
| `em_ingestor.py` | Posts summary text files to Enterprise Memory via `POST /v1/ingestions`. Usable as a module or standalone CLI |
| `eval_sa_retrieval.py` | Evaluation framework — 47 test queries, vector retrieval, LLM selection, metrics, and report generation |
| `html_utils.py` | HTML tag stripping and entity decoding for raw Method One content |

## Data Processing Pipeline

### Raw Data

The pipeline draws on two data sources from Method One:

- **27 SA JSON files** (`data/raw/standard_approaches/jsons/`): each contains the SA's title, slug, description sections (`what_is_it`, `why_do_you_need_it`, `when_to_use_it`), and a `methodsWithPhase` array that defines which methods belong to which phase in what order. For example, the "SAP Core" SA has a Design & Implement phase containing 60 methods.
- **361 method JSON files** (`data/raw/methods/`): each contains `what_is_it` and `why_do_you_need_it` descriptions. For variant methods (e.g., SAP-specific, Salesforce-specific), the parser prefers the `variantDescription` field which contains domain-specific content rather than the generic base description.

**The raw JSON data is not included in this repository.** The pipeline expects it at `../../data/raw/` relative to the method1 spike root (see `config.py` for exact paths). The raw data is only needed if you want to rerun the pipeline from scratch — the generated summaries and evaluation reports are committed to the repo and can be reviewed without it. To obtain the raw JSON files, contact andrew.poole@accenture.com.

### Pipeline Steps

#### Step 1: Parse Method JSONs (`method_parser.py`)

Reads all method JSON files and extracts two content sections per method: "What is it?" and "Why do you need it?". Produces a `dict[nid, MethodContent]` lookup from method node ID to its extracted content. This is used both for enriching SA summaries and for assembling journey plans.

#### Step 2: Parse SA JSONs (`sa_parser.py`)

Parses the 27 SA JSON files into `StandardApproach` dataclasses containing title, slug, descriptions, and a list of `Phase` objects (each containing an ordered list of `Method` objects with their deliverables).

#### Step 3: Generate Summaries

Two types of summaries are produced:

**Baseline summaries** (`output/summaries/*.txt`): concatenate the SA's description fields with phase structure and up to 20 key method names. Factual and complete (~500-800 tokens each) but not optimised for retrieval. Generated by `run_pipeline.py` by default.

**Discriminative summaries** (`output/summaries-discriminative/*.txt`): LLM-generated (gpt-4o, temperature 0.3) with a structured prompt that produces 7 mandatory sections: Summary, What this engagement involves, Domain, Technology, Engagement type, Use when, Do not use when. The key design decision is that similar SA groups (defined in `SIMILAR_SA_GROUPS` in `summary_generator.py`) are identified upfront — the 4 managed services SAs, the 3 data platform SAs, the 3 security SAs, etc. — and the LLM receives full descriptions and method content of similar SAs alongside the target SA, with explicit instructions to differentiate. This produces summaries with clear decision boundaries (~400-600 tokens each).

The prompt enforces rules like "If a statement would be equally true for 5+ other SAs, do not write it" and provides up to 15 method descriptions (prioritising SA-specific variants) for richer context.

Generated via `python run_pipeline.py --discriminative`.

#### Step 4: Ingest into Enterprise Memory (`em_ingestor.py`)

Posts each summary text file to Enterprise Memory via `POST /v1/ingestions` with tenant, classification context, language, and source ID metadata. EM handles chunking, embedding (Cohere multilingual v3, 1024 dims), BM25 indexing, and Milvus storage. Each summary becomes approximately 2-4 chunks with both dense and sparse vectors for hybrid search.

Both baseline and discriminative summaries are ingested into the same EM tenant (`em_methodone`) and classification context (`guidelines`). They are not separated at the database level — the evaluation script distinguishes them client-side by comparing returned chunk text against the on-disk summary files.

### Output Structure

```
output/
├── summaries/                  # 27 .txt — baseline summaries (committed)
├── summaries-discriminative/   # 27 .txt — discriminative summaries (committed)
├── plans/                      # 27 .json — journey plans (not committed — see Journey Plan Pipeline)
├── eval_report_*.md            # Per-approach evaluation reports (not committed)
└── eval_raw_results_*.json     # Per-approach raw results (not committed)
```

The final consolidated evaluation report is at `eval_report_final.md` in the spike root (committed).

## Journey Plan Pipeline

The journey plan pipeline is **not part of the SA retrieval evaluation** — it is a separate data transformation that produces pre-built journey plan JSONs for each SA. These are consumed by the frontend: once the two-phase retrieval selects an SA, the frontend loads the corresponding plan JSON to display the engagement's phased method sequence to the user.

### What It Produces

For each of the 27 SAs, `plan_assembler.py` walks the `methodsWithPhase` structure and produces a JSON array of steps. Each step contains a phase label, step number, step name (method title), and step description (first 2 sentences of the method's "What is it?" content). Falls back to a deliverable-based description for the ~3.6% of methods without JSON files. No LLM is involved — this is purely data transformation.

**Output:** `output/plans/{sa-slug}.json` — 27 JSON files. These are **not committed to the repository** because they are generated from the raw Method One data.

### How to Generate

Journey plan generation is part of the main pipeline (Step 4 in `run_pipeline.py`). It requires the raw Method One JSON data — both the SA JSONs and the method JSONs.

```bash
# Full pipeline (includes plan assembly)
python run_pipeline.py --skip-ingest

# Plans are written to output/plans/
```

**The raw JSON data is not included in this repository.** To obtain the SA and method JSON files required to generate journey plans, contact andrew.poole@accenture.com.

## Evaluation Methodology

### Test Suite

The evaluation uses 47 hand-crafted queries in three categories:

- **27 single-match queries**: natural-language engagement descriptions with exactly one correct SA. Range from distinctive ("We're implementing SAP S/4HANA as our core ERP system" → `sap-core`) to confusable ("We need to outsource our IT operations including incident management, service desk, and ITIL processes" → `operations-managed-services`, one of 4 managed-services SAs).
- **13 ambiguous queries**: descriptions where multiple SAs are legitimately relevant. For example, "We need managed services for our IT environment" maps to all 4 managed-services SAs.
- **7 no-match queries**: descriptions for domains not covered by any SA, such as "We need help with mergers and acquisitions due diligence". The system should return no match.

### Configurations Evaluated

Six configurations from a 2x3 matrix:

**Phase 1 only (vector retrieval):**

| Configuration | How it works |
| --- | --- |
| Raw-only (baseline) | Query EM, rank by hybrid search score, return top-K. Client-side filter retains only chunks matching raw summary files. |
| Discriminative-only | Same, but client-side filter retains only chunks matching discriminative summary files. |

**Two-phase (vector + LLM):** Phase 1 retrieves top-5 candidates. Phase 2 presents candidates with their full summaries to gpt-4o (temperature 0.0), which selects the single best match or returns "none".

| Configuration | Phase 1 source | Phase 2 summary shown to LLM |
| --- | --- | --- |
| Raw + Raw | Raw-only filter | Raw summary |
| Raw + Discriminative | Raw-only filter | Discriminative summary |
| Discriminative + Raw | Discriminative-only filter | Raw summary |
| Discriminative + Discriminative | Discriminative-only filter | Discriminative summary |

### Metrics

**Single-match (27 queries):**

- **Recall@K** (K=1,3,5): is the correct SA in the top-K results?
- **MRR** (Mean Reciprocal Rank): average of 1/rank for the correct SA
- **LLM accuracy**: does the LLM select the correct SA?
- **Candidate presence rate**: is the correct SA in the top-5 candidates? (ceiling for any Phase 2 approach)

**Ambiguous (13 queries):**

- **Coverage@5**: fraction of all valid SAs appearing in the top-5
- **LLM hit rate**: is the LLM's single selection among the valid set?

**No-match (7 queries):**

- **LLM rejection rate**: does the LLM correctly return "none"?

### Key Findings

- Two-phase approach lifts single-match accuracy from 63% to 96% (+33pp)
- N=5 candidates is the sweet spot (96.3% candidate presence rate)
- Raw summaries outperform discriminative summaries in both Phase 1 (retrieval) and Phase 2 (LLM selection) — method names provide strong BM25 keyword signal and concrete detail for LLM reasoning

Full analysis with all tables and failure breakdowns is in `eval_report_final.md`.

### Known Limitation: Document-Level Retrieval

The two-phase approach requires the full summary text for each candidate SA to present to the LLM in Phase 2. In this spike, Phase 2 reads summaries from local `.txt` files on disk. Enterprise Memory's retrieval API returns chunks, not original documents — so once a chunk is matched to an SA, there is no way to retrieve the full unchunked summary from EM alone.

A production implementation would need one of:

- An EM document retrieval API (e.g., `GET /v1/documents/{source_id}`) that returns the original ingested content
- Storing the full summary as a metadata field in the Milvus schema so any chunk hit carries the complete document
- A separate document store alongside EM, keyed by `source_id`

This is documented as a production requirement in the evaluation report's Next Steps section.

## How to Run

### Prerequisites

- Python 3.11+
- Raw Method One JSON data (only needed to rerun the pipeline — see [Raw Data](#raw-data) above)
- Access to an Enterprise Memory instance (for ingestion and vector retrieval)
- LLM API key (for discriminative summary generation and LLM-based evaluation)

```bash
pip install requests python-dotenv
```

Copy `.env.example` to `.env` and fill in the required values:

```ini
LLM_API_KEY=sk-...
LLM_API_URL=https://api.openai.com
LLM_MODEL=gpt-4o
EM_BASE_URL=https://...
EM_TENANT_ID=em_methodone
EM_CLASSIFICATION_CONTEXT=guidelines
EM_LANGUAGE=en
EM_ACCESS_TOKEN=...
```

### 1. Run the Data Pipeline

> **Note:** The generated summaries (`output/summaries/` and `output/summaries-discriminative/`) and evaluation reports are already committed to the repo. You only need to rerun the pipeline if you want to regenerate them from updated raw data. Journey plans (`output/plans/`) are **not committed** — see [Journey Plan Pipeline](#journey-plan-pipeline) for how to generate them. Steps 1-2 below require the raw JSON data.

```bash
# Full pipeline: parse → generate baseline summaries → assemble plans → ingest into EM
python run_pipeline.py

# Generate discriminative summaries instead of baseline
python run_pipeline.py --discriminative

# Skip summary generation entirely (just parse and assemble plans)
python run_pipeline.py --skip-summaries

# Skip EM ingestion (just parse, summarise, and assemble locally)
python run_pipeline.py --skip-ingest
```

### 2. Ingest Summaries into Enterprise Memory

The pipeline's Step 4 ingests summaries automatically unless `--skip-ingest` is passed. To ingest separately (e.g., to ingest discriminative summaries after generating them):

```bash
# Ingest baseline summaries (default)
python em_ingestor.py --token <JWT>

# Ingest discriminative summaries
python em_ingestor.py --token <JWT> --dir output/summaries-discriminative
```

**Important:** Both baseline and discriminative summaries are ingested into the same EM tenant and classification context. They are not separated at the database level. The evaluation script distinguishes between them client-side by comparing returned chunk text against the on-disk summary files.

### 3. Run Evaluation

The evaluation supports several approaches. All require an EM access token except `llm-rerank`.

```bash
# Phase 1 only — baseline (no chunk filtering)
python eval_sa_retrieval.py --approach baseline --token <JWT>

# Phase 1 only — discriminative (client-side filter to discriminative chunks only)
python eval_sa_retrieval.py --approach discriminative --token <JWT>

# Two-phase — vector retrieval + LLM selection
python eval_sa_retrieval.py --approach two-phase --token <JWT> --openai-key <KEY>

# Run all Phase 1 approaches and two-phase in one go
python eval_sa_retrieval.py --approach all --token <JWT> --openai-key <KEY>
```

#### Running Phase 2 Without Database Access (LLM Rerank)

The `llm-rerank` approach applies Phase 2 (LLM selection) to **saved Phase 1 JSON results** without needing access to the Enterprise Memory database or the raw JSON data. This is useful when the EM instance is unavailable — you only need the saved results files (generated by running Phase 1), the on-disk summaries (committed to the repo), and an LLM API key.

This is how the full 2x2 matrix of two-phase configurations was evaluated: Phase 1 was run once for baseline and once for discriminative (both requiring EM access), the raw results were saved as JSON, and then `llm-rerank` was run against those saved results with each summary type — no EM access needed for the Phase 2 combinations.

```bash
# Apply LLM Phase 2 to saved baseline results, using discriminative summaries
python eval_sa_retrieval.py --approach llm-rerank \
    --phase1-json output/eval_raw_results_baseline.json \
    --openai-key <KEY> \
    --llm-summaries discriminative

# Apply to both baseline and discriminative Phase 1 results, with both summary types
python eval_sa_retrieval.py --approach llm-rerank \
    --phase1-json output/eval_raw_results_baseline.json \
    --phase1-json output/eval_raw_results_discriminative.json \
    --openai-key <KEY> \
    --llm-summaries both
```

The `--llm-summaries` flag controls which summary type is shown to the LLM in Phase 2:

- `raw` — baseline description summaries from `output/summaries/`
- `discriminative` — structured summaries from `output/summaries-discriminative/` (default)
- `both` — runs Phase 2 twice, once with each summary type

Each combination produces its own results JSON and markdown report in `output/`.

## Configuration

All configuration is in `config.py`, which reads from a `.env` file in the spike directory.

| Setting | Source | Default |
| --- | --- | --- |
| `LLM_API_KEY` | `.env` | — |
| `LLM_API_URL` | `.env` | `https://api.openai.com` |
| `LLM_MODEL` | `.env` | `gpt-4o` |
| `EM_BASE_URL` | `.env` | `https://devops11.riai-le.accenture.com/riai/enterprise-memory` |
| `EM_TENANT_ID` | `.env` | `em_methodone` |
| `EM_CLASSIFICATION_CONTEXT` | `.env` | `guidelines` |
| `EM_LANGUAGE` | `.env` | `en` |
| `EM_ACCESS_TOKEN` | `.env` | — |
| `SA_JSON_DIR` | Hardcoded | `../../data/raw/standard_approaches/jsons` (relative to method1 root) |
| `METHOD_JSON_DIR` | Hardcoded | `../../data/raw/methods` (relative to method1 root) |
