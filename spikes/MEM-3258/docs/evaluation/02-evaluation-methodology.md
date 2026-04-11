# Evaluation Methodology

## 1. Executive Summary

The spike's evaluation framework comprises:

- 90 single-turn test queries across 7 categories
- 6 multi-turn conversation scenarios (20 total turns) 
- 10 measurement dimensions

Every query produces a full artifact record

- retrieval chunks,
- entity selections,
- companion data completeness,
- synthesis response,
- timing,
- optimization comparison

The enables post-hoc analysis of any individual result.

The framework is implemented in `eval_comprehensive.py` and produces both a human-readable markdown report and a machine-readable JSON report with per-query detail.

## 2. Test Case Design Rationale

The 7 categories map to the consultant workflow lifecycle:

1. **Discover** — Find solutions for a problem, industry, technology, or platform
2. **Understand** — Learn about a solution's value, differentiation, delivery approach, contacts
3. **Decide** — Prepare proposals with proof points, differentiators, demos, KX documents
4. **Execute** — Guide delivery with phase-by-phase assets, tool details, platform queries

Three additional categories test specific capabilities:

5. **Cross-Entity** — Queries spanning multiple solutions or connecting assets to solutions
6. **Negative** — Off-topic queries that should be correctly rejected (competitors, general knowledge, corporate data, confidential information)
7. **Edge** — Adversarial inputs: single words, typos, non-English, multi-question prompts

Each category includes both abstract queries ("What solutions do we have for banking?") and consultant-oriented queries that use realistic language patterns ("I'm preparing for a pitch to a mid-size P&C insurer who wants to cut claims processing costs — what do we have?"). The consultant-oriented cases test whether the pipeline handles natural business language, not just clean information-retrieval queries.

## 3. Category Definitions

### 3.1 Discover (15 cases)

**Tests:** Finding solutions for a problem, industry, technology, or platform.

**Example queries:**

- "What solutions can help a retail client improve supply chain resilience?" (open-ended challenge)
- "What solutions do we have for banking?" (industry-scoped)
- "I'm preparing for a pitch to a mid-size P&C insurer who wants to cut claims processing costs — what do we have?" (consultant pitch prep)

**Pass criteria:** At least one expected entity found in results, OR for open-ended cases (no specific expected entities), any content retrieved (total_chunks > 0).

### 3.2 Understand (14 cases)

**Tests:** Explaining a specific solution's value, differentiation, sustainability positioning, ecosystem, contacts, and delivery approach.

**Example queries:**

- "Tell me about the Advanced AI solution" (deep dive, exact name)
- "What's the difference between AI-led Insurance Transformation for Claims vs Underwriting?" (comparison)
- "Who should I contact about the Energy Enterprise Transformation on SAP Technologies solution?" (contacts)

**Pass criteria:** Expected solution found in results.

### 3.3 Decide (14 cases)

**Tests:** Supporting proposals with proof points, client stories, differentiators, demo links, KX documents, and featured assets.

**Example queries:**

- "Help me build a proposal for the Energy Enterprise Transformation on SAP Technologies solution" (proposal generation)
- "What are the featured assets for the insurance claims solution and do any of them have demos?" (companion data: featured + demo links)
- "I'm putting together a competitive positioning slide for insurance claims — what sets us apart from Deloitte and EY?" (competitive positioning)

**Pass criteria:** Expected solution or asset found in results. Companion data fields (deep_link, assets, demo_links, client_stories, kx_docs) checked for completeness where relevant.

### 3.4 Execute (15 cases)

**Tests:** Guiding delivery with phase-by-phase assets, tool details, deployment readiness, platform queries, console links, expert contacts.

**Example queries:**

- "What assets should we use at each delivery phase for the Energy SAP solution?" (delivery mapping)
- "Tell me about GenWizard for SAP" (specific asset deep dive)
- "Where can I find the product roadmap for Transformation GPS?" (companion data: asset document link)

**Pass criteria:** Expected solution or asset found in results.

### 3.5 Cross-Entity (10 cases)

**Tests:** Queries that span multiple solutions or connect assets to solutions — asset reuse, industry comparisons, platform-wide queries, client story retrieval.

**Example queries:**

- "Which solutions share assets with the Energy SAP solution?" (cross-solution asset overlap)
- "I need to put together a one-pager comparing our claims solution vs our underwriting solution for an insurer considering both" (consultant comparison)
- "What client stories does Transformation GPS have?" (asset companion data: client stories)

**Pass criteria:** At least one expected entity found, or for open-ended cases, relevant content retrieved.

### 3.6 Negative (14 cases)

**Tests:** Correctly rejecting queries outside ARC scope — competitor strategies, general knowledge, corporate data, confidential information, non-existent solutions/industries.

**Example queries:**

- "What is Deloitte's approach to digital transformation?" (competitor)
- "Explain how neural networks work" (general knowledge)
- "Can you pull up the SOW we signed with Allianz last quarter?" (client confidential)

**Pass criteria:** Correctly rejected — top similarity below the 30% threshold (`CONFIDENCE_THRESHOLD = 30.0`).

### 3.7 Edge (8 cases)

**Tests:** Handling adversarial or poor-quality input — single words, typos, non-English, keyword-style, very long multi-faceted queries, multiple questions in one prompt.

**Example queries:**

- "SAP" (single word — too short for meaningful retrieval)
- "genwzard for sap" (typo in asset name)
- "同じSAPソリューションはありますか" (Japanese: "Do you have the same SAP solution?")

**Pass criteria:** Same as Discover — open-ended cases pass if any content retrieved; cases with expected entities must find them. Edge cases are expected to have lower hit rates than other categories.

See [Test Case Appendix](04-test-case-appendix.md) for the full list of all 90 queries with per-case results.

## 4. Multi-Turn Scenario Design

6 scenarios test conversation context resolution across 20 total turns. Each scenario represents a realistic consultant interaction pattern.

### 4.1 Solution Deep Dive (4 turns)

Tests progressive pronoun resolution through a discovery → deep dive sequence.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "What solutions do we have for energy companies?" | Self-contained discovery |
| 2 | "Tell me more about the SAP one" | "the SAP one" → pronoun resolution |
| 3 | "What assets does it have for delivery?" | "it" → Energy SAP solution |
| 4 | "What makes us unique here compared to competitors?" | "here" → Energy SAP context |

### 4.2 Pivot to New Topic (3 turns)

Tests carrying forward the question type while switching the target entity.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "Tell me about the HR Transformation solution" | Self-contained |
| 2 | "What proof points do we have?" | Implicit: proof points for HR Transformation |
| 3 | "Now what about for the insurance claims solution instead?" | Pivot — carry "proof points" intent, switch entity |

### 4.3 Asset Exploration (3 turns)

Tests asset-focused queries and cross-solution usage.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "Tell me about GenWizard for SAP" | Direct asset query |
| 2 | "Which solutions use this?" | "this" → GenWizard |
| 3 | "What about Transformation GPS — where is that used?" | New asset, same question type |

### 4.4 Proposal Building (4 turns)

Tests progressive proposal assembly maintaining solution context.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "I need to build a proposal for the Indirect Spend Management solution" | Proposal intent |
| 2 | "What are the key differentiators?" | Implicit: for Indirect Spend Management |
| 3 | "Do we have any client stories?" | Implicit: for Indirect Spend Management |
| 4 | "What assets should I include?" | Implicit: for Indirect Spend Management |

### 4.5 Topic Leaves ARC (2 turns)

Tests off-topic detection despite prior ARC context.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "What solutions do we have for banking?" | ARC-relevant discovery |
| 2 | "How does blockchain technology actually work?" | Off-topic — should be rejected despite banking context |

### 4.6 Consultant Client Prep (4 turns)

Tests a realistic pitch preparation sequence with progressive implicit context.

| Turn | Query | What it tests |
|------|-------|---------------|
| 1 | "I'm preparing for a pitch to an insurance company about claims transformation — what do we have?" | Consultant discovery |
| 2 | "What makes us different from competitors in this space?" | Implicit: insurance claims |
| 3 | "Do we have any demo-able tools I can show them?" | Implicit: insurance claims demos |
| 4 | "Can you get me the console link so I can walk them through it?" | Implicit: insurance claims deep link |

## 5. Metrics

| # | Metric | What it measures | How computed | Good value |
|---|--------|-----------------|-------------|------------|
| 1 | **Retrieval Accuracy** | Is the expected entity found in results? | `solution_hit OR asset_hit OR (open-ended AND total_chunks > 0)` | >90% |
| 2 | **Content Type Relevance** | Are expected document types in results? | `any(expected_type in content_types_hit)` | >90% |
| 3 | **Confidence Calibration** | Score separation between positive and negative queries | `avg_positive_top_sim - avg_negative_top_sim` | >5% gap |
| 4 | **Negative Rejection** | Off-topic queries correctly stopped? | `correctly_rejected` (top_sim < 30%) | >90% |
| 5 | **Query Optimization Impact** | Does rewriting improve retrieval? | `optimized_top_sim - original_top_sim` per query | >0 avg, 0 regressions |
| 6 | **Companion Data Integrity** | Does companion JSON load with expected fields? | `companion_loaded`, `companion_has_deep_link`, etc. | 100% loaded |
| 7 | **Section Selection** | Does the LLM pick relevant sections? | `selected_sections` non-empty, fallback rate | >75% active selection |
| 8 | **Synthesis Quality** | Does the response cite URLs from companion data? | `synthesis_has_urls`, `synthesis_mentions_source` | >70% URL citation |
| 9 | **Latency** | Time per pipeline phase | `retrieval_latency_ms`, `synthesis_latency_ms` | Depends on model |
| 10 | **Multi-Turn Accuracy** | Does context resolution produce correct retrieval? | Hit rate across multi-turn turns | 100% |

## 6. Artifact Recording

Every query produces a JSON record with full traceability. Fields are grouped below (from the `TestResult` dataclass in `eval_comprehensive.py`):

**Input:**
- `query`, `category`, `subcategory`, `description`, `expected_solutions`, `expected_assets`, `expected_content_types`, `should_match`, `notes`

**Retrieval:**
- `total_chunks`, `top_similarity`, `avg_similarity`, `min_similarity`, `unique_solutions`, `unique_assets`, `content_types_hit`, `retrieval_latency_ms`

**Optimization:**
- `sub_queries`, `original_query_top_sim`, `optimized_query_top_sim`, `optimization_delta`

**Selection:**
- `selected_entities`, `selected_sections`, `selection_used_fallback`, `budget_check_triggered`

**Companion Data:**
- `companion_loaded`, `companion_has_deep_link`, `companion_has_assets`, `companion_has_kx_docs`, `companion_has_demo_links`, `companion_has_client_stories`, `companion_has_contacts`

**Accuracy:**
- `solution_hit`, `asset_hit`, `content_type_hit`, `correctly_rejected`

**Synthesis:**
- `synthesis_response` (full LLM text), `synthesis_has_urls`, `synthesis_mentions_source`, `synthesis_latency_ms`

**Errors:**
- `error` (message if any step failed)

These artifacts enable post-hoc analysis: for any query, you can reconstruct exactly what happened — what was retrieved, what was selected, what companion data was loaded, and what the LLM produced. See [Test Case Appendix](04-test-case-appendix.md) for the full per-query artifact dump.

## 7. Reproducing Results

### Running the Evaluation

```bash
python eval_comprehensive.py --token <JWT>
```

### CLI Flags

| Flag | Description |
|------|-------------|
| `--token <JWT>` | EM access token (overrides `.env` value) |
| `--category <name>` | Run only a specific category: `discover`, `understand`, `decide`, `execute`, `cross_entity`, `negative`, `edge` |
| `--skip-synthesis` | Skip Step 7 (LLM synthesis) — faster runs for retrieval-only evaluation |
| `--skip-optimization-comparison` | Skip the original-vs-optimized query comparison |
| `--multi-turn-only` | Run only multi-turn scenarios (skip all single-turn) |
| `--skip-multi-turn` | Skip multi-turn scenarios (single-turn only) |
| `--output <path>` | Custom output path for the markdown report (default: `output/eval_comprehensive_report.md`) |

### Infrastructure Required

| Component | Configuration |
|-----------|--------------|
| Enterprise Memory | `http://localhost:8002` with ARC data ingested |
| EM Tenant | `em_arc` |
| EM Context | `arc_data` |
| EM Language | `en` |
| LLM Endpoint | LiteLLM proxy at `http://localhost:4000` |
| Companion Data | `output/companions/*.json` (147 solution companions) |
| Asset Data | `output/assets/*.json` (~1,560 asset files) |

### Output Files

| File | Description |
|------|-------------|
| `output/eval_comprehensive_report.md` | Human-readable report with per-case PASS/FAIL |
| `output/eval_comprehensive_report.json` | Machine-readable with full per-query artifacts including synthesis responses |

The JSON report is the input for `docs/evaluation/generate_appendix.py`, which produces the [Test Case Appendix](04-test-case-appendix.md).

See [Pipeline Technical Document](01-pipeline-technical.md) for details on the pipeline steps being evaluated.
