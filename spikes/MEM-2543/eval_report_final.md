# SA Retrieval Evaluation — Final Report

**Date:** 2026-03-23
**Spike:** MEM-2543
**Tenant:** em_methodone | **Context:** guidelines

---

## 1. Executive Summary

This spike evaluated whether Enterprise Memory (a Milvus vector database with hybrid search) can match natural-language client engagement descriptions to the correct Standard Approach from Accenture's Method One methodology. We tested 6 retrieval configurations across 47 queries and found that a two-phase approach — vector retrieval for candidate recall, then LLM selection for precision — lifts single-match accuracy from 63% to 96%. Raw summaries (concatenated SA descriptions with method names) outperform LLM-generated discriminative summaries in both Phase 1 retrieval and Phase 2 selection. The best configuration — raw Phase 1 with raw Phase 2 summaries — achieves 96.3% single-match accuracy, 92.3% ambiguous hit rate, and 100% no-match rejection. Candidate set size N=5 is the sweet spot, capturing 96.3% of correct answers while keeping the LLM context manageable. We recommend the two-phase approach with raw summaries and N=5 candidates.

---

## 2. Background: The Problem

### What is Method One?

Method One is Accenture's methodology platform. It defines how engagements are delivered — what work to do, in what order, using which methods. The platform contains 361 methods (the "how-to" units for producing deliverables), organised into 22 method groups, and 27 **Standard Approaches** (SAs).

### What is a Standard Approach?

A Standard Approach is a pre-defined engagement archetype. Each SA sequences a subset of methods into phases and stages for a specific type of work. Examples include "SAP Core" (implementing SAP S/4HANA as a core ERP system), "Application Managed Services" (ongoing support for enterprise applications post-go-live), and "Data Platform Modernization" (redesigning data architecture for cloud-native analytics). The 27 SAs range from 35 to 94 methods each.

### The Retrieval Problem

When a client describes their need — "We want to migrate our on-premises applications to the cloud as-is without changing any code" — the system must identify which SA(s) are relevant. This is the entry point to the entire methodology: selecting the wrong SA means the wrong methods, wrong phases, and wrong guidance downstream. The challenge is that client descriptions use natural language while SAs are defined by structured methodology content, creating a semantic gap between what users say and what the system stores.

---

## 3. Data Pipeline

### 3a. Raw Data

The evaluation draws on two data sources from Method One:

- **27 SA JSON files**, each containing: title, slug, `what_is_it` (description), `why_do_you_need_it`, `when_to_use_it`, phases (with constituent methods and deliverables). For example, the "SAP Core" SA describes a stage-gated transformation programme across Discover & Envision, Design & Implement, and Run & Evolve phases, with 60 methods in the Design & Implement phase alone.
- **361 method JSON files**, each containing `what_is_it` and `why_do_you_need_it` descriptions. These are used to enrich SA summaries with information about the most distinctive methods within each approach.

### 3b. Processed Data — Two Summary Types

Each SA is represented by two summary types, generated through different strategies:

**Raw summaries** (`output/summaries/`) concatenate the SA's description fields — `what_is_it`, `why_do_you_need_it`, `when_to_use_it` — with the phase structure and key method names. These are factual and complete (~500–800 tokens each) but not optimised for retrieval. For example, the SAP Core raw summary begins:

> *SAP Core standard approach is the way to deliver traditional and compressed transformation programs. It applies to stage gated delivery covering three phases such as Discover & Envision, Design & Implement, Run & Evolve...*
>
> *Key methods: Define Architecture Blueprint, Design Architecture for SAP Core, Design & Model Business Processes for SAP Core...*

**Discriminative summaries** (`output/summaries-discriminative/`) are LLM-generated (gpt-4o, temperature 0.3) with 7 mandatory sections: Summary, What this engagement involves, Domain, Technology, Engagement type, Use when, Do not use when. Critically, the generation prompt identifies groups of similar SAs upfront (e.g., the 4 managed services SAs, the 3 data platform SAs, the 3 security SAs) and explicitly instructs the LLM to differentiate each SA from its neighbours. This produces summaries with clear decision boundaries (~400–600 tokens each). The same SAP Core SA becomes:

> *Summary: This approach is specifically designed for delivering comprehensive SAP transformations, focusing on creating a clean, future-proof digital core...*
>
> *Use when: Use this approach when a client is transitioning from legacy systems to SAP S/4HANA, consolidating multiple ERPs into a unified SAP solution, or establishing a new SAP ERP system.*
>
> *Do not use when: Do not use this approach for non-SAP ERP migrations or when the focus is on rehosting or replatforming existing SAP systems without a comprehensive transformation. For rehosting, consider the "Application Migration & Modernization for Rehosting" SA...*

The raw summary is comprehensive but flat — it describes what SAP Core *is*. The discriminative summary adds decision logic — when to use it and, crucially, when *not* to.

### 3c. What Ends Up in Enterprise Memory

Both summary types are ingested into Enterprise Memory (Milvus) as separate documents via the `POST /v1/ingestions` API. Enterprise Memory chunks the text, generates embeddings (Cohere multilingual v3, 1024 dimensions), and builds a BM25 keyword index. At query time, it performs hybrid search: dense semantic similarity and BM25 keyword matching combined via Reciprocal Rank Fusion (RRF). Each SA produces approximately 2–4 chunks per summary type in the vector store, all tagged with the SA's slug for post-retrieval grouping.

Both summary types are ingested into the same EM tenant and classification context. They are not separated at the database level. The evaluation script distinguishes between them client-side by normalizing chunk text and comparing it against the on-disk summary files to classify each returned chunk as belonging to one summary type or the other.

---

## 4. Evaluation Design

### 4a. Test Suite

The evaluation uses 47 hand-crafted queries in three categories:

- **27 single-match queries**: natural-language engagement descriptions with exactly one correct SA. These range from distinctive queries like *"We're implementing SAP S/4HANA as our core ERP system"* (→ `sap-core`) to confusable ones like *"We need to outsource our IT operations including incident management, service desk, and ITIL processes"* (→ `operations-managed-services`, one of 4 managed-services SAs).
- **13 ambiguous queries**: descriptions where multiple SAs are legitimately relevant. For example, *"We need managed services for our IT environment"* maps to all 4 managed-services SAs; *"We need help with AI and generative AI initiatives"* maps to both `generative-ai-agent-delivery` and `responsible-ai`.
- **7 no-match queries**: descriptions for domains not covered by any SA, such as *"We need help with mergers and acquisitions due diligence"* or *"We want to produce a TV commercial for our new product launch"*. The system should return no match.

Together, these test precision (single-match), ambiguity handling (ambiguous), and rejection capability (no-match).

### 4b. Approaches Evaluated

We evaluated 6 configurations from a 2×3 matrix:

**Phase 1 only (vector retrieval):** Query Enterprise Memory, rank results by hybrid search score, take the top-K. Both summary types exist in the same EM collection, so the evaluation script classifies each returned chunk by normalizing its text (rejoining hyphen-wrapped line breaks, collapsing whitespace) and checking whether it is a substring of a raw or discriminative on-disk summary file. Two variants:
- **Raw-only (baseline):** filter to retain only chunks matching raw summary files
- **Discriminative-only:** filter to retain only chunks matching discriminative summary files

**Two-phase (vector + LLM):** Phase 1 retrieves the top-5 candidates. Phase 2 presents those candidates — with their full summaries — to gpt-4o (temperature 0.0), which selects the single best match or returns "none". Four variants from a 2×2 matrix:
- Phase 1 source: raw-only or discriminative-only
- Phase 2 summary type shown to the LLM: raw or discriminative

### 4c. Metrics

**Single-match queries (27):**
- **Recall@K** (K=1,3,5): is the correct SA in the top-K vector results? Measures Phase 1 retrieval quality.
- **MRR** (Mean Reciprocal Rank): average of 1/rank for the correct SA. Higher MRR means correct answers rank higher on average.
- **LLM accuracy**: does the LLM select the correct SA? The end-to-end metric.
- **Candidate presence rate**: is the correct SA in the top-5 candidates passed to the LLM? This is the ceiling for any Phase 2 approach — the LLM cannot select what it cannot see.
- **LLM accuracy when candidate present**: of the cases where the correct SA is in the candidate set, how often does the LLM pick it? Measures LLM selection quality independent of Phase 1 recall.

**Ambiguous queries (13):**
- **Coverage@5** (Phase 1): fraction of all valid SAs appearing in the top-5. Measures how well vector search surfaces the full set of relevant options.
- **LLM hit rate**: is the LLM's single selection among the valid set? The LLM must commit to one answer, which is a harder but more production-relevant task than surfacing all options.

**No-match queries (7):**
- **LLM rejection rate**: does the LLM correctly return "none"? Measures the system's ability to avoid false positives when no SA applies.

---

## 5. Results

### 5a. Does the Two-Phase Approach Meaningfully Improve Retrieval Alone?

**Yes. It is the single largest improvement observed in this evaluation.**

#### Single-Match Accuracy (27 queries)

| Configuration | Accuracy | Improvement over Phase 1 |
|---------------|----------|--------------------------|
| Raw vector only (Recall@1) | 17/27 (63.0%) | — |
| Discriminative vector only (Recall@1) | 15/27 (55.6%) | — |
| Raw Phase 1 + Raw LLM | 26/27 (96.3%) | +33.3pp |
| Raw Phase 1 + Disc LLM | 24/27 (88.9%) | +25.9pp |
| Disc Phase 1 + Raw LLM | 22/27 (81.5%) | +25.9pp |
| Disc Phase 1 + Disc LLM | 24/27 (88.9%) | +33.3pp |

The best configuration (Raw→Raw) achieves 100% LLM selection accuracy when the correct candidate is present (26/26), with its single failure caused by the correct SA (`operations-managed-services`) ranking 9th in Phase 1 — outside the top-5 candidate window.

#### Ambiguous Query Hit Rate (13 queries)

| Configuration | Hit Rate |
|---------------|----------|
| Raw vector Coverage@5 | 79.5% |
| Disc vector Coverage@5 | 73.7% |
| Raw → Raw LLM | 12/13 (92.3%) |
| Raw → Disc LLM | 12/13 (92.3%) |
| Disc → Raw LLM | 13/13 (100.0%) |
| Disc → Disc LLM | 12/13 (92.3%) |

Note: vector-only Coverage@5 and LLM hit rate measure different things — Coverage@5 is the fraction of *all* valid SAs appearing in the top-5, while LLM hit rate is whether the *single* LLM selection is among the valid set.

#### No-Match Rejection (7 queries)

| Configuration | Rejection Rate |
|---------------|----------------|
| Vector-only (threshold-based) | Requires tuning; no clean separation gap |
| Raw → Raw LLM | 7/7 (100.0%) |
| Raw → Disc LLM | 6/7 (85.7%) |
| Disc → Raw LLM | 6/7 (85.7%) |
| Disc → Disc LLM | 6/7 (85.7%) |

Raw→Raw is the only configuration that achieves perfect no-match rejection. All other configurations produce one false positive on the "M&A due diligence" query (see §6).

### 5b. Does the Size of N (Retrieved Candidates) Improve Performance?

**Yes, dramatically — but with diminishing returns after N=5.**

The rank distribution from Phase 1 vector retrieval shows where correct SAs land:

#### Raw Phase 1 Rank Distribution

| Rank | Count | Cumulative (= Recall@N) |
|------|-------|------------------------|
| 1 | 17 | 17/27 (63.0%) |
| 2 | 5 | 22/27 (81.5%) |
| 3 | 0 | 22/27 (81.5%) |
| 4 | 4 | 26/27 (96.3%) |
| 5 | 0 | 26/27 (96.3%) |
| 6+ | 1 | 27/27 (100.0%) |

#### Discriminative Phase 1 Rank Distribution

| Rank | Count | Cumulative (= Recall@N) |
|------|-------|------------------------|
| 1 | 15 | 15/27 (55.6%) |
| 2 | 2 | 17/27 (63.0%) |
| 3 | 5 | 22/27 (81.5%) |
| 4 | 1 | 23/27 (85.2%) |
| 5 | 2 | 25/27 (92.6%) |
| 6+ | 1 | 26/27 (96.3%) |
| Not found | 1 | — |

The discriminative Phase 1 loses one SA entirely (`application-managed-services` not found in top results) and another at rank 9, vs the raw Phase 1 which finds all 27 SAs with the worst at rank 9.

#### Implied LLM Accuracy Ceiling by N

| N | Candidate Presence Rate (Raw) | Max Possible LLM Accuracy (at 100% selection) |
|---|-------------------------------|------------------------------------------------|
| 1 | 63.0% | 63.0% |
| 3 | 81.5% | 81.5% |
| 5 | 96.3% | **96.3%** (observed with Raw→Raw) |
| 10 | 100% | 100% |

**Key insight:** The jump from N=1 to N=3 captures the bulk of the improvement (+18.5pp). N=3 to N=5 adds another 14.8pp. N=5 to N=10 would add at most 3.7pp (recovering 1 query) but doubles the LLM context, which may degrade selection precision and no-match rejection.

**N=5 is the sweet spot** — it captures 96.3% of correct SAs while keeping the LLM's candidate evaluation manageable. Notably, the Raw→Raw configuration achieves the theoretical maximum at N=5: every candidate-present query is selected correctly.

#### When Does Larger N Help Most?

Larger N disproportionately helps **confusable SA groups** where vector similarity is high across multiple related SAs:

- **Managed Services** (4 SAs): the correct SA often ranks 2nd–5th because all 4 share vocabulary
- **Security** (3 SAs): CTEM, IVM, and Identity Security have overlapping terminology
- **Data Platform** (3 SAs): rehosting, replatforming, and modernization share "data platform" and "cloud" terms

For distinctive SAs (SAP, Salesforce, Oracle, eCommerce), the correct SA is almost always rank 1 — larger N provides no benefit.

### 5c. Do Discriminative Summaries Improve Performance?

**No. Raw summaries outperform discriminative summaries in both Phase 1 retrieval and Phase 2 selection.**

This is a reversal of earlier findings that were based on broken chunk filtering (see §5d for the explanation).

#### Phase 1 Impact (vector retrieval quality)

| Metric | Raw (baseline) | Discriminative | Delta |
|--------|---------------|----------------|-------|
| Recall@1 | 17/27 (63.0%) | 15/27 (55.6%) | −7.4pp |
| Recall@3 | 22/27 (81.5%) | 22/27 (81.5%) | 0 |
| Recall@5 | 26/27 (96.3%) | 25/27 (92.6%) | −3.7pp |
| MRR | 0.763 | 0.683 | −0.080 |
| Ambiguous Coverage@5 | 79.5% | 73.7% | −5.8pp |

Raw summaries are better for vector retrieval across every metric. Two properties explain this:

1. **Method names as discriminators:** Raw summaries include up to 20 key method names per SA (e.g., "Design Architecture for SAP Core", "Design & Model Business Processes for SAP Core"). These domain-specific terms provide strong BM25 keyword signal that directly matches terminology users are likely to use in queries. Discriminative summaries omit method names in favour of abstract categorisation.

2. **More BM25 surface area:** At 500–800 tokens vs 400–600, raw summaries provide more keyword content for the BM25 component of hybrid search. The additional tokens are domain-specific descriptions and method names — exactly the kind of content that benefits keyword matching.

#### Phase 2 Impact (LLM selection quality)

| Configuration (Phase 1 → Phase 2) | Single Acc. | When Present | Ambiguous Hit | No-Match Rejection |
|------------------------------------|-------------|--------------|---------------|--------------------|
| Raw → Raw | 26/27 (96.3%) | 26/26 (100%) | 12/13 (92.3%) | 7/7 (100%) |
| Raw → Disc | 24/27 (88.9%) | 24/26 (92.3%) | 12/13 (92.3%) | 6/7 (85.7%) |
| Disc → Raw | 22/27 (81.5%) | 22/25 (88.0%) | 13/13 (100%) | 6/7 (85.7%) |
| Disc → Disc | 24/27 (88.9%) | 24/25 (96.0%) | 12/13 (92.3%) | 6/7 (85.7%) |

Raw summaries in Phase 2 yield the highest when-present accuracy (100% for Raw→Raw, 88.0% for Disc→Raw). Discriminative summaries in Phase 2 introduce two additional failures not seen with raw summaries:

- `data-platform-modernization` → LLM selects `data-platform-migration-replatforming` (the "Do not use when" section creates confusion between similar data platform SAs)
- `art-reinvention` → LLM selects `journey-reinvented-operations` (contrastive language references between these SAs causes the LLM to second-guess)

### 5d. Why Do Raw Summaries Outperform Discriminative?

This result was initially surprising — the discriminative summaries were specifically designed to help distinguish similar SAs. Three factors explain why raw summaries win:

1. **Method names are the strongest discriminators.** Each SA contains a unique set of methods with domain-specific titles ("Design Architecture for SAP Core", "Configure Salesforce CPQ", "Assess Cloud Readiness"). These method names appear in raw summaries but not in discriminative summaries. When a user queries "We want to implement SAP S/4HANA", the BM25 component matches "SAP" directly in the method names, providing a strong retrieval signal.

2. **Contrastive language confuses both vectors and LLMs.** Discriminative summaries contain phrases like "Do not use when the focus is on rehosting — consider Application Migration & Modernization for Rehosting". This introduces the name and vocabulary of *other* SAs into each summary, which (a) pulls embeddings of similar SAs closer together in vector space, harming Phase 1 separation, and (b) gives the LLM conflicting signals in Phase 2 by presenting the names and scopes of alternatives within each candidate's description.

3. **Abstract categorisation loses specificity.** Discriminative summaries replace concrete descriptions with abstract categories ("Domain: Enterprise Resource Planning", "Engagement type: Transformation"). These high-level labels are shared across many SAs and provide less discriminative power than the specific method names and process descriptions in raw summaries.

#### Note on Earlier Results

Earlier evaluation runs showed discriminative summaries outperforming raw summaries. Those results were based on a broken chunk filtering implementation where the `_is_raw_chunk` filter rejected 95%+ of chunks (falling back to `not _is_discriminative_chunk`, which defaulted to `True` for unmatched text). This meant the "baseline" approach was effectively querying a mixed collection while the "discriminative" approach was also querying a mixed collection with a slightly different bias. After fixing the normalisation logic to properly classify chunks by comparing against on-disk summary files (handling EM's line-wrapping and hyphen-break normalisation), the corrected results show raw summaries consistently outperforming discriminative.

---

## 6. Persistent Failure Analysis

### Single-Match LLM Failures by Configuration

| Configuration | Failures | Details |
|---------------|----------|---------|
| Raw → Raw | 1/27 | `operations-managed-services` (candidate absent — rank 9) |
| Raw → Disc | 3/27 | `operations-managed-services` (absent), `data-platform-modernization` → `data-platform-migration-replatforming`, `art-reinvention` → `journey-reinvented-operations` |
| Disc → Raw | 5/27 | `application-managed-services` (absent), `application-migration-modernization-replatforming` (absent), `infrastructure-vulnerability-management` → `continuous-threat-exposure-management-ctem`, `art-reinvention` → `journey-reinvented-operations`, `journey-reinvented-operations` → `art-reinvention` |
| Disc → Disc | 3/27 | `application-managed-services` (absent), `application-migration-modernization-replatforming` (absent), `art-reinvention` → `journey-reinvented-operations` |

#### Recurring Patterns

**`operations-managed-services` — retrieval failure (raw Phase 1):** This SA ranks 9th in the raw Phase 1, outside the top-5 candidate window. The query "outsource IT operations including incident management, service desk, and ITIL processes" shares significant vocabulary with `unified-approach-managed-services`, which subsumes operations. The LLM reasonably selects the unified approach as the closest available option.

**`application-managed-services` — retrieval failure (discriminative Phase 1):** This SA drops out of the top-5 entirely when discriminative summaries are used for Phase 1 retrieval. The discriminative summary's abstract categorisation loses the specific application support terminology that would match the query.

**`art-reinvention` vs `journey-reinvented-operations` — persistent LLM confusion:** These two SAs confuse the LLM across 3 of 4 configurations. Both describe organisational transformation and operational reinvention. The LLM swaps them in both directions depending on which appears higher in the candidate ranking. Only Raw→Raw avoids this failure entirely — because both SAs are retrieved and the raw summaries provide enough concrete detail (method names, specific deliverables) for the LLM to distinguish them.

### No-Match False Positives

| Configuration | Rejection Rate | False Positive |
|---------------|---------------|----------------|
| Raw → Raw | 7/7 (100%) | — |
| Raw → Disc | 6/7 (85.7%) | "M&A due diligence" → `transformation-strategy-integrated-roadmap` |
| Disc → Raw | 6/7 (85.7%) | "M&A due diligence" → `unified-approach-managed-services` |
| Disc → Disc | 6/7 (85.7%) | "M&A due diligence" → `transformation-strategy-integrated-roadmap` |

The "M&A due diligence" query is the hardest no-match case — due diligence involves governance and risk assessment, which have surface-level overlap with transformation strategy. Raw→Raw is the only configuration that correctly rejects it, likely because the raw summary's concrete method names make it clear that `transformation-strategy-integrated-roadmap` is about technology transformation, not financial due diligence.

---

## 7. Recommendation

**Use the two-phase approach with raw summaries in both Phase 1 and Phase 2, with N=5 candidates.**

| Component | Recommendation | Rationale |
|-----------|---------------|-----------|
| Phase 1 | Raw summaries | Higher Recall@5 (96.3% vs 92.6%), better MRR (0.763 vs 0.683), method names provide strong BM25 signal |
| Phase 2 summary type | Raw summaries | 100% selection accuracy when candidate present (vs 92–96% with discriminative), perfect no-match rejection |
| Candidate set size (N) | 5 | Captures 96.3% of correct SAs; N=3 loses 14.8pp, N=10 adds at most 3.7pp |
| LLM temperature | 0.0 | Selection task requires determinism, not creativity |

The raw summary generation is a simple concatenation of SA description fields and method names — no LLM call required. The ongoing cost is one LLM call per user query for Phase 2 selection. Given the 33pp accuracy improvement over vector-only retrieval, this cost is justified for any deployment where SA selection accuracy matters.

### Next Steps

Moving from spike to production would require:
- **Larger and more representative test suite:** The 47 test queries were hand-crafted to cover the SA space, but they reflect how *we* think users will describe their engagements. Production users may phrase things very differently — shorter or vaguer descriptions, heavy use of internal jargon, multi-intent queries ("we need to migrate to SAP and then manage it"), or descriptions that mix business outcomes with technical requirements. The evaluation results are bounded by the prompt distribution we tested against, and production performance will depend on how well that distribution matches real user behaviour. A production evaluation needs 200+ queries drawn from actual user inputs (e.g., RFP excerpts, intake form submissions) with multiple annotators for ground-truth labels, particularly for the ambiguous and no-match categories.
- **Latency benchmarking:** the two-phase approach adds one LLM call per query. End-to-end latency (vector search + LLM selection) needs measurement against user experience requirements.
- **Cost analysis:** per-query cost of the Phase 2 LLM call at production volume.
- **SA evolution handling:** Method One is actively maintained. The pipeline needs a process for regenerating summaries and re-ingesting when SAs are added, modified, or retired.
- **Separate ingestion per summary type:** Both summary types are currently ingested into the same EM collection and distinguished client-side via text normalisation and substring matching. A production system should ingest only the chosen summary type (raw) into its own collection, eliminating the need for client-side filtering and the associated fragility.
- **Document-level retrieval from Enterprise Memory:** The two-phase approach requires the full summary text for each candidate SA to present to the LLM in Phase 2. In this spike, summaries are read from local `.txt` files. A production implementation cannot depend on local files — it needs a way to retrieve the original, unchunked document from Enterprise Memory given a `source_id`. This requires either: (a) an EM document retrieval API (e.g., `GET /v1/documents/{source_id}`) that returns the original ingested content, or (b) storing the full summary as a metadata field in the Milvus schema so that any chunk hit carries the complete document. Without this capability, the system would need a separate document store alongside EM, adding operational complexity.

---

## 8. Output Files

The evaluation script generates per-approach result files in `output/` (not committed to the repo). These can be regenerated by rerunning the evaluation — see the README for instructions.

| File | Contents |
|------|----------|
| `output/eval_raw_results_baseline.json` | Phase 1 raw-only: full ranked lists per query |
| `output/eval_raw_results_discriminative.json` | Phase 1 discriminative-only: full ranked lists per query |
| `output/eval_raw_results_llm_rerank_baseline_raw.json` | Phase 2: raw candidates + raw summaries |
| `output/eval_raw_results_llm_rerank_baseline_discriminative.json` | Phase 2: raw candidates + discriminative summaries |
| `output/eval_raw_results_llm_rerank_discriminative_raw.json` | Phase 2: discriminative candidates + raw summaries |
| `output/eval_raw_results_llm_rerank_discriminative_discriminative.json` | Phase 2: discriminative candidates + discriminative summaries |

All JSON files contain per-query ranked candidate lists, LLM selections, and computed metrics for post-hoc analysis.
