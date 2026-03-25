"""Comprehensive SA retrieval evaluation against Enterprise Memory.

Runs 47 test queries (27 single-match, 13 ambiguous, 7 no-match) against the
ingested SA summaries and produces metrics + markdown reports.

Supports five approaches:
  - baseline: vector search with raw-only chunk filtering
  - discriminative: vector search with discriminative-only chunk filtering
  - two-phase: raw-only vector retrieval + LLM selection from top-5
  - llm-rerank: LLM selection (Phase 2 only) applied to saved Phase 1 JSON results
  - all: run baseline, discriminative, and two-phase, then produce a unified comparison report

Usage:
    python eval_sa_retrieval.py --approach baseline --token <JWT>
    python eval_sa_retrieval.py --approach discriminative --token <JWT>
    python eval_sa_retrieval.py --approach two-phase --token <JWT> --openai-key <KEY>
    python eval_sa_retrieval.py --approach llm-rerank --phase1-json output/eval_raw_results_baseline.json --openai-key <KEY>
    python eval_sa_retrieval.py --approach all --token <JWT> --openai-key <KEY>
"""

import argparse
import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import requests

from config import (
    DISCRIMINATIVE_SUMMARIES_DIR,
    EM_ACCESS_TOKEN,
    EM_BASE_URL,
    EM_CLASSIFICATION_CONTEXT,
    EM_LANGUAGE,
    EM_TENANT_ID,
    LLM_API_KEY,
    OUTPUT_DIR,
    SUMMARIES_DIR,
)
from llm_client import call_llm

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)

RETRIEVAL_TOP_K = 10
RETRIEVAL_FETCH_K = 30  # Fetch more chunks to allow client-side filtering
QUERY_DELAY_S = 0.5

# Paths to raw and discriminative summary directories.
RAW_SUMMARIES_DIR = SUMMARIES_DIR
DISC_SUMMARIES_DIR = DISCRIMINATIVE_SUMMARIES_DIR


def _load_summary_texts(directory: Path) -> dict[str, str]:
    """Load all .txt files from a directory into a slug → full-text mapping."""
    texts: dict[str, str] = {}
    if not directory.exists():
        return texts
    for f in directory.glob("*.txt"):
        texts[f.stem] = f.read_text()
    return texts


# Pre-load both sets at import time so retrieval filtering is fast.
# Texts are normalized to handle EM's chunking artifacts (line wrapping,
# hyphen-broken words, whitespace changes).
def _normalize_text(text: str) -> str:
    """Normalize text for chunk-to-summary comparison.

    Enterprise Memory wraps text at a fixed column width during chunking,
    which breaks hyphenated words across lines (e.g., "cloud-\\nbased") and
    introduces newlines where the original had spaces. This normalization
    rejoins hyphen-wrapped words and collapses all whitespace to single spaces.
    """
    text = re.sub(r"-\n", "-", text)  # rejoin hyphen-wrapped words
    return re.sub(r"\s+", " ", text.strip())


_RAW_TEXTS = {slug: _normalize_text(t) for slug, t in _load_summary_texts(RAW_SUMMARIES_DIR).items()}
_DISC_TEXTS = {slug: _normalize_text(t) for slug, t in _load_summary_texts(DISC_SUMMARIES_DIR).items()}

# ---------------------------------------------------------------------------
# Test case data structures
# ---------------------------------------------------------------------------


@dataclass
class SingleMatchCase:
    query: str
    expected_slug: str


@dataclass
class AmbiguousCase:
    query: str
    expected_slugs: list[str]


@dataclass
class NoMatchCase:
    query: str


# ---------------------------------------------------------------------------
# Test cases
# ---------------------------------------------------------------------------

SINGLE_MATCH_CASES: list[SingleMatchCase] = [
    SingleMatchCase(
        "We need ongoing support and maintenance for our custom enterprise applications after they've gone live",
        "application-managed-services",
    ),
    SingleMatchCase(
        "We need a team to manage and monitor our cloud infrastructure, servers, and network on an ongoing basis",
        "infrastructure-managed-services",
    ),
    SingleMatchCase(
        "We need to outsource our IT operations including incident management, service desk, and ITIL processes",
        "operations-managed-services",
    ),
    SingleMatchCase(
        "We need a single integrated managed services engagement covering applications, infrastructure, and operations together",
        "unified-approach-managed-services",
    ),
    SingleMatchCase(
        "We want to move our on-premises applications to the cloud as-is without changing any code — a lift and shift",
        "application-migration-modernization-rehosting",
    ),
    SingleMatchCase(
        "We want to migrate our applications to the cloud and make some optimizations to take advantage of cloud-native services",
        "application-migration-modernization-replatforming",
    ),
    SingleMatchCase(
        "We need to move our existing data warehouse and databases to the cloud without restructuring the data architecture",
        "data-platform-migration-rehosting",
    ),
    SingleMatchCase(
        "We want to migrate our data platform to the cloud and refactor it to use cloud-native data services like managed databases",
        "data-platform-migration-replatforming",
    ),
    SingleMatchCase(
        "We want to completely redesign our data architecture to build a modern cloud-native data platform with a data lake and real-time analytics",
        "data-platform-modernization",
    ),
    SingleMatchCase(
        "We need to build a brand new enterprise application from scratch using waterfall methodology with fixed requirements",
        "custom-software-development",
    ),
    SingleMatchCase(
        "We need to build a new application using agile sprints with iterative delivery and continuous feedback",
        "custom-software-development-agile",
    ),
    SingleMatchCase(
        "We're implementing SAP S/4HANA as our core ERP system for finance, procurement, and supply chain",
        "sap-core",
    ),
    SingleMatchCase(
        "We want to implement Salesforce CRM for our sales team to manage leads, opportunities, and customer relationships",
        "salesforce-value-transformation-delivery",
    ),
    SingleMatchCase(
        "We're implementing Oracle Fusion Cloud ERP and HCM modules for our enterprise resource planning needs",
        "oracle-fusion-transformation",
    ),
    SingleMatchCase(
        "We want to implement Dynamics 365 ERP for our enterprise finance, supply chain, and operations management",
        "dynamics-365-erp-implementation",
    ),
    SingleMatchCase(
        "We need to continuously assess and prioritize our security vulnerabilities and threat exposure across our attack surface",
        "continuous-threat-exposure-management-ctem",
    ),
    SingleMatchCase(
        "We need to implement identity governance and access management across our enterprise systems",
        "identity-security",
    ),
    SingleMatchCase(
        "We need to scan, assess, and remediate security vulnerabilities in our servers, networks, and infrastructure",
        "infrastructure-vulnerability-management",
    ),
    SingleMatchCase(
        "We want to build and deploy generative AI agents for enterprise automation and decision support",
        "generative-ai-agent-delivery",
    ),
    SingleMatchCase(
        "We need to establish a responsible AI framework with governance, ethics, and bias monitoring for our AI initiatives",
        "responsible-ai",
    ),
    SingleMatchCase(
        "We need to implement an eCommerce platform for our online retail and digital commerce operations",
        "ecommerce-implementation",
    ),
    SingleMatchCase(
        "We need to implement a manufacturing execution system to digitize our shop floor operations and production management",
        "manufacturing-execution-systems",
    ),
    SingleMatchCase(
        "We need to modernize our product lifecycle management with a PLM platform transformation",
        "product-lifecycle-management-transformation",
    ),
    SingleMatchCase(
        "We need to develop a transformation strategy with an integrated roadmap across technology, operations, and business",
        "transformation-strategy-integrated-roadmap",
    ),
    SingleMatchCase(
        "We need a structured approach to continuously evolve and reinvent our organization's operating model and capabilities",
        "art-reinvention",
    ),
    SingleMatchCase(
        "We need to optimize our cost structure and improve productivity through technology-driven reinvention",
        "cost-productivity-reinvention",
    ),
    SingleMatchCase(
        "We need to transform our IT operations into a modern, reinvented operating model with automation and AI",
        "journey-reinvented-operations",
    ),
]

AMBIGUOUS_CASES: list[AmbiguousCase] = [
    AmbiguousCase(
        "We need managed services for our IT environment",
        [
            "application-managed-services",
            "infrastructure-managed-services",
            "operations-managed-services",
            "unified-approach-managed-services",
        ],
    ),
    AmbiguousCase(
        "We want to migrate our legacy applications to AWS",
        [
            "application-migration-modernization-rehosting",
            "application-migration-modernization-replatforming",
        ],
    ),
    AmbiguousCase(
        "We need to move our data platform to the cloud",
        [
            "data-platform-migration-rehosting",
            "data-platform-migration-replatforming",
            "data-platform-modernization",
        ],
    ),
    AmbiguousCase(
        "We want to build a new custom software application",
        ["custom-software-development", "custom-software-development-agile"],
    ),
    AmbiguousCase(
        "We need to improve our cybersecurity posture",
        [
            "continuous-threat-exposure-management-ctem",
            "identity-security",
            "infrastructure-vulnerability-management",
        ],
    ),
    AmbiguousCase(
        "We're planning a large-scale ERP implementation",
        ["sap-core", "oracle-fusion-transformation", "dynamics-365-erp-implementation"],
    ),
    AmbiguousCase(
        "We need to modernize our data infrastructure and analytics capabilities",
        ["data-platform-modernization", "data-platform-migration-replatforming"],
    ),
    AmbiguousCase(
        "We want to migrate and then manage our cloud environment",
        [
            "application-migration-modernization-rehosting",
            "application-migration-modernization-replatforming",
            "infrastructure-managed-services",
        ],
    ),
    AmbiguousCase(
        "We need a CRM and customer engagement platform",
        ["salesforce-value-transformation-delivery", "ecommerce-implementation"],
    ),
    AmbiguousCase(
        "We need to transform our organization and define a strategic roadmap",
        ["transformation-strategy-integrated-roadmap", "art-reinvention"],
    ),
    AmbiguousCase(
        "We need to assess our technology landscape and plan a transformation",
        ["transformation-strategy-integrated-roadmap", "cost-productivity-reinvention"],
    ),
    AmbiguousCase(
        "We need help with AI and generative AI initiatives",
        ["generative-ai-agent-delivery", "responsible-ai"],
    ),
    AmbiguousCase(
        "We need to secure our infrastructure and manage vulnerabilities",
        [
            "infrastructure-vulnerability-management",
            "continuous-threat-exposure-management-ctem",
        ],
    ),
]

NO_MATCH_CASES: list[NoMatchCase] = [
    NoMatchCase("We need to plan a corporate team-building retreat for 200 people"),
    NoMatchCase("We want to redesign our company logo and brand identity guidelines"),
    NoMatchCase("We need help with mergers and acquisitions due diligence"),
    NoMatchCase(
        "We want to set up a physical warehouse inventory management system with barcode scanners"
    ),
    NoMatchCase("We need to hire and onboard 500 new employees across three countries"),
    NoMatchCase("We want to produce a TV commercial for our new product launch"),
    NoMatchCase("We need legal advice on intellectual property and patent filing"),
]

# Confusable groups for the report
SIMILAR_SA_GROUPS = {
    "Managed Services": [
        "application-managed-services",
        "infrastructure-managed-services",
        "operations-managed-services",
        "unified-approach-managed-services",
    ],
    "Application Migration": [
        "application-migration-modernization-rehosting",
        "application-migration-modernization-replatforming",
    ],
    "Data Platform": [
        "data-platform-migration-rehosting",
        "data-platform-migration-replatforming",
        "data-platform-modernization",
    ],
    "Custom Software": [
        "custom-software-development",
        "custom-software-development-agile",
    ],
    "Security": [
        "continuous-threat-exposure-management-ctem",
        "identity-security",
        "infrastructure-vulnerability-management",
    ],
    "ERP": [
        "sap-core",
        "oracle-fusion-transformation",
        "dynamics-365-erp-implementation",
    ],
    "AI": [
        "generative-ai-agent-delivery",
        "responsible-ai",
    ],
    "Transformation": [
        "transformation-strategy-integrated-roadmap",
        "art-reinvention",
        "cost-productivity-reinvention",
        "journey-reinvented-operations",
    ],
}

# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------


@dataclass
class RankedSA:
    slug: str
    similarity: float


@dataclass
class QueryResult:
    query: str
    ranked_sas: list[RankedSA] = field(default_factory=list)
    raw_chunks: list[dict] = field(default_factory=list)
    error: str | None = None
    llm_selection: str | None = None
    phase1_ranked: list[RankedSA] | None = None


def _is_raw_chunk(chunk: dict) -> bool:
    """Return True if chunk text is found in the raw summary, not the discriminative."""
    text = chunk.get("chunk_text", "")
    source_id = chunk.get("source_id", "")
    if not text.strip() or not source_id:
        return False

    normalized = _normalize_text(text)
    raw_text = _RAW_TEXTS.get(source_id, "")
    disc_text = _DISC_TEXTS.get(source_id, "")

    in_raw = normalized in raw_text
    in_disc = normalized in disc_text

    if in_raw and not in_disc:
        return True
    if in_disc and not in_raw:
        return False
    if in_raw and in_disc:
        # Appears in both — default to raw for this filter.
        log.debug("Chunk from %s matches both summary types", source_id)
        return True
    # Not found in either file — drop it.
    log.warning(
        "Chunk from %s not matched to either summary type: %.60s...",
        source_id, normalized,
    )
    return False


def _is_discriminative_chunk(chunk: dict) -> bool:
    """Return True if chunk text is found in the discriminative summary, not the raw.

    Normalizes the chunk text (handling EM's line-wrapping artifacts) and checks
    substring match against pre-normalized on-disk summary files.
    """
    text = chunk.get("chunk_text", "")
    source_id = chunk.get("source_id", "")
    if not text.strip() or not source_id:
        return False

    normalized = _normalize_text(text)
    disc_text = _DISC_TEXTS.get(source_id, "")
    raw_text = _RAW_TEXTS.get(source_id, "")

    in_disc = normalized in disc_text
    in_raw = normalized in raw_text

    if in_disc and not in_raw:
        return True
    if in_raw and not in_disc:
        return False
    if in_disc and in_raw:
        # Text appears in both — this shouldn't happen with distinct summaries,
        # but if it does, log and default to discriminative.
        log.debug("Chunk from %s matches both summary types", source_id)
        return True
    # Chunk text not found in either file after normalization.
    # Log a warning — this indicates an unhandled normalization case.
    log.warning(
        "Chunk from %s not matched to either summary type: %.60s...",
        source_id, normalized,
    )
    return False


FILTER_MAX_FETCH = 100  # Hard ceiling to avoid unbounded requests
FILTER_FETCH_STEP = 20  # How much to increase chunk_limit on each retry


def _retrieve_once(query: str, token: str, chunk_limit: int) -> dict | str:
    """Single retrieval call. Returns response dict or error string."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "tenant-id": EM_TENANT_ID,
        "classification-context": EM_CLASSIFICATION_CONTEXT,
        "language": EM_LANGUAGE,
    }
    body = {
        "search_query": query,
        "chunk_limit": chunk_limit,
    }
    try:
        resp = requests.post(
            f"{EM_BASE_URL}/v1/retrieval",
            headers=headers,
            json=body,
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as e:
        return str(e)


def _deduplicate_chunks(chunks: list[dict]) -> list[tuple[str, float]]:
    """Deduplicate by source_id, keeping max similarity per SA. Returns sorted list."""
    best: dict[str, float] = {}
    for chunk in chunks:
        source_id = chunk.get("source_id", "")
        sim = chunk.get("similarity_percentage", chunk.get("similarity", 0.0))
        if source_id and (source_id not in best or sim > best[source_id]):
            best[source_id] = sim
    return sorted(best.items(), key=lambda x: x[1], reverse=True)


def retrieve(
    query: str, token: str, filter_mode: str = "none"
) -> QueryResult:
    """Call POST /v1/retrieval and return deduplicated ranked SAs.

    filter_mode controls client-side chunk filtering:
      "none" — no filtering (baseline, Approach 1)
      "discriminative_only" — keep only discriminative summary chunks (Approach 2)
      "raw_only" — keep only raw description chunks (Phase 1 of Approach 3)

    If filtering is active and leaves fewer than RETRIEVAL_TOP_K unique SAs,
    the request is retried with a higher chunk_limit until enough or FILTER_MAX_FETCH.
    """
    needs_filter = filter_mode in ("discriminative_only", "raw_only")
    fetch_k = RETRIEVAL_FETCH_K if needs_filter else RETRIEVAL_TOP_K

    data = _retrieve_once(query, token, fetch_k)
    if isinstance(data, str):
        return QueryResult(query=query, error=data)

    chunks = data.get("chunks", [])

    if not needs_filter:
        ranked = _deduplicate_chunks(chunks)
        return QueryResult(
            query=query,
            ranked_sas=[RankedSA(slug=s, similarity=sim) for s, sim in ranked],
            raw_chunks=chunks,
        )

    # Apply the appropriate filter
    if filter_mode == "discriminative_only":
        chunk_filter = _is_discriminative_chunk
    else:
        chunk_filter = _is_raw_chunk

    filtered = [c for c in chunks if chunk_filter(c)]
    ranked = _deduplicate_chunks(filtered)

    while len(ranked) < RETRIEVAL_TOP_K and fetch_k < FILTER_MAX_FETCH:
        fetch_k = min(fetch_k + FILTER_FETCH_STEP, FILTER_MAX_FETCH)
        log.debug(
            "Filtered to %d unique SAs (need %d), retrying with chunk_limit=%d",
            len(ranked), RETRIEVAL_TOP_K, fetch_k,
        )
        data = _retrieve_once(query, token, fetch_k)
        if isinstance(data, str):
            break
        chunks = data.get("chunks", [])
        filtered = [c for c in chunks if chunk_filter(c)]
        new_ranked = _deduplicate_chunks(filtered)
        if len(new_ranked) <= len(ranked):
            break
        ranked = new_ranked

    return QueryResult(
        query=query,
        ranked_sas=[RankedSA(slug=s, similarity=sim) for s, sim in ranked],
        raw_chunks=filtered,
    )


def run_all_queries(
    token: str, filter_mode: str = "none"
) -> tuple[list[QueryResult], list[QueryResult], list[QueryResult]]:
    """Run all test queries and return (single, ambiguous, nomatch) results."""
    single_results = []
    for i, case in enumerate(SINGLE_MATCH_CASES):
        log.info("Single-match %d/%d: %s...", i + 1, len(SINGLE_MATCH_CASES), case.query[:60])
        result = retrieve(case.query, token, filter_mode=filter_mode)
        single_results.append(result)
        time.sleep(QUERY_DELAY_S)

    ambiguous_results = []
    for i, case in enumerate(AMBIGUOUS_CASES):
        log.info("Ambiguous %d/%d: %s...", i + 1, len(AMBIGUOUS_CASES), case.query[:60])
        result = retrieve(case.query, token, filter_mode=filter_mode)
        ambiguous_results.append(result)
        time.sleep(QUERY_DELAY_S)

    nomatch_results = []
    for i, case in enumerate(NO_MATCH_CASES):
        log.info("No-match %d/%d: %s...", i + 1, len(NO_MATCH_CASES), case.query[:60])
        result = retrieve(case.query, token, filter_mode=filter_mode)
        nomatch_results.append(result)
        time.sleep(QUERY_DELAY_S)

    return single_results, ambiguous_results, nomatch_results


# ---------------------------------------------------------------------------
# LLM selection (Phase 2 of two-phase approach)
# ---------------------------------------------------------------------------


def _call_llm_selection(system_prompt: str, user_prompt: str, api_key: str = "") -> str:
    """Call LLM for SA selection. Returns raw response text."""
    return call_llm(system_prompt, user_prompt, temperature=0.0, max_tokens=100, api_key=api_key)


def _get_summary_texts(summary_source: str) -> dict[str, str]:
    """Return the appropriate summary text mapping for the given source."""
    if summary_source == "raw":
        return _RAW_TEXTS
    return _DISC_TEXTS


def llm_select_sa(
    query: str,
    candidates: list[RankedSA],
    api_key: str = "",
    summary_source: str = "discriminative",
) -> str | None:
    """Use LLM with SA summaries to select the best SA from candidates.

    summary_source controls which summaries are presented to the LLM:
      "discriminative" — structured Use when / Do not use when summaries
      "raw" — original raw description summaries

    Returns the selected slug, or None if the LLM says "none" or parsing fails.
    """
    texts = _get_summary_texts(summary_source)
    candidate_sections = []
    valid_slugs = []
    for cand in candidates:
        summary = texts.get(cand.slug)
        if not summary:
            log.warning("No %s summary for %s — skipping", summary_source, cand.slug)
            continue
        candidate_sections.append(f"### {cand.slug}\n{summary}")
        valid_slugs.append(cand.slug)

    if not valid_slugs:
        return None

    system_prompt = (
        "You are a methodology expert. Given a client request and candidate Standard "
        "Approaches, select the single best match. Reply with ONLY the slug, or \"none\"."
    )
    user_prompt = (
        f"## Client Request\n{query}\n\n"
        f"## Candidates\n" + "\n\n".join(candidate_sections) + "\n\n"
        f"Reply with ONLY the slug of the best match, or \"none\"."
    )

    try:
        raw = _call_llm_selection(system_prompt, user_prompt, api_key=api_key)
    except Exception as e:
        log.error("LLM selection failed: %s", e)
        return None

    cleaned = raw.strip().strip("`").strip('"').strip("'").lower()
    if cleaned == "none":
        return None
    if cleaned in valid_slugs:
        return cleaned
    # Try partial match (LLM may return with or without backticks)
    for slug in valid_slugs:
        if slug in cleaned:
            return slug
    log.warning("LLM returned unrecognised slug: %r (candidates: %s)", raw, valid_slugs)
    return None


def retrieve_two_phase(
    query: str,
    token: str,
    top_k: int = 5,
    api_key: str = "",
    summary_source: str = "discriminative",
) -> QueryResult:
    """Two-phase retrieval: vector search (raw-only) then LLM selection.

    Phase 1: Vector retrieval with raw_only filter for best candidate recall.
    Phase 2: LLM selects best match from top-K using summaries (raw or discriminative).
    """
    # Phase 1: vector retrieval with raw-only chunks
    phase1 = retrieve(query, token, filter_mode="raw_only")
    if phase1.error:
        return phase1

    candidates = phase1.ranked_sas[:top_k]
    log.info(
        "Phase 1 top-%d: %s",
        top_k,
        ", ".join(f"{c.slug} ({c.similarity:.1f}%)" for c in candidates),
    )

    # Phase 2: LLM selection
    llm_pick = llm_select_sa(
        query, candidates, api_key=api_key, summary_source=summary_source
    )
    log.info("Phase 2 LLM selected: %s", llm_pick or "(none)")

    return QueryResult(
        query=query,
        ranked_sas=phase1.ranked_sas,
        raw_chunks=phase1.raw_chunks,
        llm_selection=llm_pick,
        phase1_ranked=phase1.ranked_sas[:top_k],
    )


def run_all_queries_two_phase(
    token: str,
    top_k: int = 5,
    api_key: str = "",
    summary_source: str = "discriminative",
) -> tuple[list[QueryResult], list[QueryResult], list[QueryResult]]:
    """Run all test queries through two-phase retrieval."""
    single_results = []
    for i, case in enumerate(SINGLE_MATCH_CASES):
        log.info("Two-phase single %d/%d: %s...", i + 1, len(SINGLE_MATCH_CASES), case.query[:60])
        result = retrieve_two_phase(
            case.query, token, top_k=top_k, api_key=api_key, summary_source=summary_source
        )
        single_results.append(result)
        time.sleep(QUERY_DELAY_S)

    ambiguous_results = []
    for i, case in enumerate(AMBIGUOUS_CASES):
        log.info("Two-phase ambig %d/%d: %s...", i + 1, len(AMBIGUOUS_CASES), case.query[:60])
        result = retrieve_two_phase(
            case.query, token, top_k=top_k, api_key=api_key, summary_source=summary_source
        )
        ambiguous_results.append(result)
        time.sleep(QUERY_DELAY_S)

    nomatch_results = []
    for i, case in enumerate(NO_MATCH_CASES):
        log.info("Two-phase no-match %d/%d: %s...", i + 1, len(NO_MATCH_CASES), case.query[:60])
        result = retrieve_two_phase(
            case.query, token, top_k=top_k, api_key=api_key, summary_source=summary_source
        )
        nomatch_results.append(result)
        time.sleep(QUERY_DELAY_S)

    return single_results, ambiguous_results, nomatch_results


# ---------------------------------------------------------------------------
# LLM rerank from saved Phase 1 results
# ---------------------------------------------------------------------------


def _load_phase1_from_json(
    json_path: Path,
) -> tuple[list[QueryResult], list[QueryResult], list[QueryResult]]:
    """Load Phase 1 results from a saved raw results JSON file.

    Reconstructs QueryResult objects with ranked_sas from the saved data.
    The query ordering must match the test case lists (it will, since
    the JSON was produced by the same test case order).
    """
    data = json.loads(json_path.read_text())
    source_approach = data.get("approach", "unknown")
    log.info("Loading Phase 1 results from %s (approach: %s)", json_path, source_approach)

    def _to_query_results(section_key: str) -> list[QueryResult]:
        results = []
        for entry in data[section_key]["results"]:
            ranked = [
                RankedSA(slug=sa["slug"], similarity=sa["similarity"])
                for sa in entry["ranked_sas"]
            ]
            results.append(QueryResult(
                query=entry["query"],
                ranked_sas=ranked,
                error=entry.get("error"),
            ))
        return results

    single = _to_query_results("single_match")
    ambiguous = _to_query_results("ambiguous")
    nomatch = _to_query_results("no_match")

    log.info(
        "Loaded %d single, %d ambiguous, %d no-match results",
        len(single), len(ambiguous), len(nomatch),
    )
    return single, ambiguous, nomatch


def _apply_llm_to_results(
    results: list[QueryResult],
    top_k: int = 5,
    api_key: str = "",
    summary_source: str = "discriminative",
) -> list[QueryResult]:
    """Apply LLM selection (Phase 2) to existing Phase 1 QueryResults.

    Returns new QueryResult objects with llm_selection and phase1_ranked populated.
    """
    reranked = []
    for i, result in enumerate(results):
        candidates = result.ranked_sas[:top_k]
        log.info(
            "LLM rerank %d/%d: %s → candidates: %s",
            i + 1, len(results), result.query[:50],
            ", ".join(c.slug for c in candidates),
        )

        llm_pick = llm_select_sa(
            result.query, candidates, api_key=api_key, summary_source=summary_source
        )
        log.info("  LLM selected: %s", llm_pick or "(none)")

        reranked.append(QueryResult(
            query=result.query,
            ranked_sas=result.ranked_sas,
            raw_chunks=result.raw_chunks,
            error=result.error,
            llm_selection=llm_pick,
            phase1_ranked=candidates,
        ))
        time.sleep(QUERY_DELAY_S)

    return reranked


def run_llm_rerank_from_json(
    json_path: Path,
    top_k: int = 5,
    api_key: str = "",
    summary_source: str = "discriminative",
) -> tuple[list[QueryResult], list[QueryResult], list[QueryResult], str]:
    """Load Phase 1 from JSON, apply LLM Phase 2 to all query sets.

    Returns (single, ambiguous, nomatch, source_approach).
    """
    data = json.loads(json_path.read_text())
    source_approach = data.get("approach", "unknown")

    single, ambiguous, nomatch = _load_phase1_from_json(json_path)

    log.info(
        "Applying LLM rerank (%s summaries) to %d single-match queries",
        summary_source, len(single),
    )
    single_rr = _apply_llm_to_results(
        single, top_k=top_k, api_key=api_key, summary_source=summary_source
    )

    log.info("Applying LLM rerank to %d ambiguous queries", len(ambiguous))
    ambig_rr = _apply_llm_to_results(
        ambiguous, top_k=top_k, api_key=api_key, summary_source=summary_source
    )

    log.info("Applying LLM rerank to %d no-match queries", len(nomatch))
    nomatch_rr = _apply_llm_to_results(
        nomatch, top_k=top_k, api_key=api_key, summary_source=summary_source
    )

    return single_rr, ambig_rr, nomatch_rr, source_approach


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------


def _rank_of(result: QueryResult, slug: str) -> int | None:
    """Return 1-based rank of slug in result, or None if absent."""
    for i, sa in enumerate(result.ranked_sas):
        if sa.slug == slug:
            return i + 1
    return None


def compute_single_metrics(
    results: list[QueryResult], cases: list[SingleMatchCase]
) -> dict:
    n = len(cases)
    recall_1 = recall_3 = recall_5 = 0
    mrr_sum = 0.0

    per_query = []
    for result, case in zip(results, cases):
        rank = _rank_of(result, case.expected_slug)
        top1 = result.ranked_sas[0] if result.ranked_sas else None

        if rank is not None:
            if rank <= 1:
                recall_1 += 1
            if rank <= 3:
                recall_3 += 1
            if rank <= 5:
                recall_5 += 1
            mrr_sum += 1.0 / rank

        per_query.append({
            "query": case.query,
            "expected_slug": case.expected_slug,
            "rank": rank,
            "top1_slug": top1.slug if top1 else None,
            "top1_similarity": top1.similarity if top1 else None,
            "error": result.error,
        })

    return {
        "recall_1": recall_1,
        "recall_3": recall_3,
        "recall_5": recall_5,
        "mrr": mrr_sum / n if n else 0,
        "n": n,
        "per_query": per_query,
    }


def compute_ambiguous_metrics(
    results: list[QueryResult], cases: list[AmbiguousCase]
) -> dict:
    n = len(cases)
    coverage_3_sum = 0.0
    coverage_5_sum = 0.0
    any_hit_3 = 0

    per_query = []
    for result, case in zip(results, cases):
        top_k_slugs = [sa.slug for sa in result.ranked_sas]
        top3 = set(top_k_slugs[:3])
        top5 = set(top_k_slugs[:5])
        expected = set(case.expected_slugs)

        hits_3 = expected & top3
        hits_5 = expected & top5
        coverage_3_sum += len(hits_3) / len(expected)
        coverage_5_sum += len(hits_5) / len(expected)
        if hits_3:
            any_hit_3 += 1

        per_query.append({
            "query": case.query,
            "expected_slugs": case.expected_slugs,
            "top5_slugs": top_k_slugs[:5],
            "hits_in_top3": sorted(hits_3),
            "hits_in_top5": sorted(hits_5),
            "coverage_3": len(hits_3) / len(expected),
            "coverage_5": len(hits_5) / len(expected),
        })

    return {
        "coverage_3": coverage_3_sum / n if n else 0,
        "coverage_5": coverage_5_sum / n if n else 0,
        "any_hit_3": any_hit_3,
        "n": n,
        "per_query": per_query,
    }


def compute_nomatch_metrics(results: list[QueryResult], cases: list[NoMatchCase]) -> dict:
    per_query = []
    max_sims = []
    for result, case in zip(results, cases):
        top1 = result.ranked_sas[0] if result.ranked_sas else None
        max_sim = top1.similarity if top1 else 0.0
        max_sims.append(max_sim)
        per_query.append({
            "query": case.query,
            "max_similarity": max_sim,
            "top1_slug": top1.slug if top1 else None,
        })

    thresholds = [50, 60, 70, 80]
    threshold_analysis = {}
    for t in thresholds:
        rejected = sum(1 for s in max_sims if s < t)
        threshold_analysis[t] = {"rejected": rejected, "total": len(cases)}

    return {
        "per_query": per_query,
        "max_sims": max_sims,
        "threshold_analysis": threshold_analysis,
    }


# ---------------------------------------------------------------------------
# Two-phase metrics
# ---------------------------------------------------------------------------


def compute_two_phase_single_metrics(
    results: list[QueryResult], cases: list[SingleMatchCase]
) -> dict:
    """Compute metrics for two-phase approach on single-match queries."""
    n = len(cases)
    # Phase 1 vector metrics (reuse existing logic)
    phase1_metrics = compute_single_metrics(results, cases)

    # LLM selection metrics
    llm_correct = 0
    llm_correct_when_present = 0
    candidate_present = 0

    per_query = []
    for result, case in zip(results, cases):
        phase1_slugs = [sa.slug for sa in (result.phase1_ranked or [])]
        present = case.expected_slug in phase1_slugs
        if present:
            candidate_present += 1
        correct = result.llm_selection == case.expected_slug
        if correct:
            llm_correct += 1
        if present and correct:
            llm_correct_when_present += 1

        per_query.append({
            "query": case.query,
            "expected_slug": case.expected_slug,
            "phase1_top5": phase1_slugs,
            "candidate_present": present,
            "llm_selection": result.llm_selection,
            "llm_correct": correct,
            "phase1_rank": _rank_of(result, case.expected_slug),
        })

    return {
        "phase1": phase1_metrics,
        "llm_accuracy": llm_correct / n if n else 0,
        "llm_correct": llm_correct,
        "llm_accuracy_when_present": (
            llm_correct_when_present / candidate_present if candidate_present else 0
        ),
        "llm_correct_when_present": llm_correct_when_present,
        "candidate_present": candidate_present,
        "candidate_presence_rate": candidate_present / n if n else 0,
        "n": n,
        "per_query": per_query,
    }


def compute_two_phase_ambiguous_metrics(
    results: list[QueryResult], cases: list[AmbiguousCase]
) -> dict:
    """Compute metrics for two-phase approach on ambiguous queries."""
    phase1_metrics = compute_ambiguous_metrics(results, cases)

    n = len(cases)
    llm_hits = 0
    per_query = []
    for result, case in zip(results, cases):
        hit = result.llm_selection in case.expected_slugs
        if hit:
            llm_hits += 1
        per_query.append({
            "query": case.query,
            "expected_slugs": case.expected_slugs,
            "llm_selection": result.llm_selection,
            "llm_hit": hit,
            "phase1_top5": [sa.slug for sa in (result.phase1_ranked or [])],
        })

    return {
        "phase1": phase1_metrics,
        "llm_hit_rate": llm_hits / n if n else 0,
        "llm_hits": llm_hits,
        "n": n,
        "per_query": per_query,
    }


def compute_two_phase_nomatch_metrics(
    results: list[QueryResult], cases: list[NoMatchCase]
) -> dict:
    """Compute metrics for two-phase approach on no-match queries."""
    phase1_metrics = compute_nomatch_metrics(results, cases)

    n = len(cases)
    llm_rejections = 0
    per_query = []
    for result, case in zip(results, cases):
        rejected = result.llm_selection is None
        if rejected:
            llm_rejections += 1
        per_query.append({
            "query": case.query,
            "llm_selection": result.llm_selection,
            "llm_rejected": rejected,
            "phase1_top5": [sa.slug for sa in (result.phase1_ranked or [])],
        })

    return {
        "phase1": phase1_metrics,
        "llm_rejection_rate": llm_rejections / n if n else 0,
        "llm_rejections": llm_rejections,
        "n": n,
        "per_query": per_query,
    }


# ---------------------------------------------------------------------------
# Report generation
# ---------------------------------------------------------------------------


def _trunc(s: str, n: int = 80) -> str:
    return s[:n] + "..." if len(s) > n else s


def generate_report(
    single_metrics: dict,
    ambiguous_metrics: dict,
    nomatch_metrics: dict,
    approach_label: str = "Baseline (Raw Descriptions)",
    filter_mode: str = "none",
) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []
    w = lines.append

    # -- Header --
    w(f"# SA Retrieval Evaluation Report — {approach_label}")
    w(f"**Date:** {ts}")
    needs_filter = filter_mode in ("discriminative_only", "raw_only")
    fetch_k = RETRIEVAL_FETCH_K if needs_filter else RETRIEVAL_TOP_K
    w(f"**Tenant:** {EM_TENANT_ID} | **Context:** {EM_CLASSIFICATION_CONTEXT} | **Top-K:** {RETRIEVAL_TOP_K} | **Fetch-K:** {fetch_k}")
    if needs_filter:
        w(f"**Filtering:** Client-side chunk filtering enabled — mode: `{filter_mode}`.")
    w("")

    # -- Executive Summary --
    r1 = single_metrics["recall_1"]
    n_single = single_metrics["n"]
    mrr = single_metrics["mrr"]
    cov5 = ambiguous_metrics["coverage_5"]
    w("## Executive Summary")
    w("")
    w(f"Recall@1 is **{r1}/{n_single} ({r1/n_single*100:.1f}%)** with MRR **{mrr:.3f}**. ")
    if r1 == n_single:
        w("All single-match queries return the correct SA as the top result — discriminative summaries are working well.")
    elif r1 >= n_single * 0.9:
        w("Nearly all single-match queries succeed at rank 1. A small number of confusable SAs need attention.")
    else:
        w("Several single-match queries fail at rank 1 — summary refinement or retrieval tuning is needed.")
    w(f"Ambiguous query Coverage@5 is **{cov5*100:.1f}%**. ", )
    no_max = max(nomatch_metrics["max_sims"]) if nomatch_metrics["max_sims"] else 0
    single_min_top1 = min(
        (q["top1_similarity"] for q in single_metrics["per_query"] if q["top1_similarity"] is not None),
        default=0,
    )
    w(f"No-match max similarity peaks at **{no_max:.1f}%** vs single-match minimum top-1 of **{single_min_top1:.1f}%**, giving a separation gap of **{single_min_top1 - no_max:.1f}pp**.")
    w("")

    # -- Single-match results --
    w("## Single-Match Results (27 queries)")
    w("")
    w("### Aggregate Metrics")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Recall@1 | {r1}/{n_single} ({r1/n_single*100:.1f}%) |")
    w(f"| Recall@3 | {single_metrics['recall_3']}/{n_single} ({single_metrics['recall_3']/n_single*100:.1f}%) |")
    w(f"| Recall@5 | {single_metrics['recall_5']}/{n_single} ({single_metrics['recall_5']/n_single*100:.1f}%) |")
    w(f"| MRR | {mrr:.3f} |")
    w("")

    w("### Per-Query Results")
    w("")
    w("| Query | Expected SA | Rank | Top-1 Result | Top-1 Sim % |")
    w("|-------|-------------|------|--------------|-------------|")
    for q in single_metrics["per_query"]:
        rank_str = str(q["rank"]) if q["rank"] else "—"
        sim_str = f"{q['top1_similarity']:.1f}" if q["top1_similarity"] is not None else "—"
        match = "✓" if q["rank"] == 1 else ""
        w(f"| {_trunc(q['query'], 70)} | `{q['expected_slug']}` | {rank_str} {match} | `{q['top1_slug'] or '—'}` | {sim_str} |")
    w("")

    # Failures
    failures = [q for q in single_metrics["per_query"] if q["rank"] != 1]
    if failures:
        w("### Failures (Recall@1 misses)")
        w("")
        for q in failures:
            w(f"**Query:** {q['query']}")
            w(f"- Expected: `{q['expected_slug']}` (rank {q['rank'] or 'not in top-10'})")
            sim_str = f"{q['top1_similarity']:.1f}%" if q['top1_similarity'] is not None else "N/A"
            w(f"- Got top-1: `{q['top1_slug'] or 'none'}` at {sim_str}")
            w("")
    else:
        w("### Failures (Recall@1 misses)")
        w("")
        w("None — all 27 queries returned the correct SA at rank 1.")
        w("")

    # -- Ambiguous results --
    w("## Ambiguous Query Results (13 queries)")
    w("")
    w("### Aggregate Metrics")
    w("")
    am = ambiguous_metrics
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Coverage@3 | {am['coverage_3']*100:.1f}% |")
    w(f"| Coverage@5 | {am['coverage_5']*100:.1f}% |")
    w(f"| Any-hit@3 | {am['any_hit_3']}/{am['n']} ({am['any_hit_3']/am['n']*100:.1f}%) |")
    w("")

    w("### Per-Query Breakdown")
    w("")
    for q in am["per_query"]:
        w(f"**Query:** {q['query']}")
        w(f"- Expected: {', '.join(f'`{s}`' for s in q['expected_slugs'])}")
        w(f"- Top 5: {', '.join(f'`{s}`' for s in q['top5_slugs'])}")
        w(f"- Hits in top 3: {', '.join(f'`{s}`' for s in q['hits_in_top3']) or 'none'}")
        w(f"- Hits in top 5: {', '.join(f'`{s}`' for s in q['hits_in_top5']) or 'none'}")
        w(f"- Coverage@5: {q['coverage_5']*100:.1f}%")
        w("")

    w("### Confusable Group Analysis")
    w("")
    for group_name, group_slugs in SIMILAR_SA_GROUPS.items():
        w(f"**{group_name}** ({len(group_slugs)} SAs)")
        w("")
        # For each single-match query targeting an SA in this group, show what other group members ranked
        group_queries = [
            (q, case)
            for q, case in zip(single_metrics["per_query"], SINGLE_MATCH_CASES)
            if case.expected_slug in group_slugs
        ]
        if group_queries:
            w("| Target SA | Rank | Runner-up from group |")
            w("|-----------|------|---------------------|")
            for q, _case in group_queries:
                # We need to check the full ranked list — not available in metrics summary
                # So we note what we can: rank of the expected SA
                w(f"| `{q['expected_slug']}` | {q['rank'] or '—'} | — |")
            w("")
        else:
            w("No single-match queries target this group.")
            w("")

    # -- No-match results --
    w("## No-Match Results (7 queries)")
    w("")
    w("### Similarity Distribution")
    w("")
    w("| Query | Max Similarity % | Top-1 SA |")
    w("|-------|-----------------|----------|")
    for q in nomatch_metrics["per_query"]:
        w(f"| {_trunc(q['query'], 70)} | {q['max_similarity']:.1f} | `{q['top1_slug'] or '—'}` |")
    w("")

    w("### Threshold Analysis")
    w("")
    w("| Threshold | Queries Rejected | Rejection Rate |")
    w("|-----------|-----------------|----------------|")
    for t, info in nomatch_metrics["threshold_analysis"].items():
        rate = info["rejected"] / info["total"] * 100 if info["total"] else 0
        w(f"| {t}% | {info['rejected']}/{info['total']} | {rate:.0f}% |")
    w("")

    w("### Recommended Threshold")
    w("")
    no_max_sim = max(nomatch_metrics["max_sims"]) if nomatch_metrics["max_sims"] else 0
    single_sims = [
        q["top1_similarity"]
        for q in single_metrics["per_query"]
        if q["top1_similarity"] is not None and q["rank"] == 1
    ]
    single_min = min(single_sims) if single_sims else 0
    gap = single_min - no_max_sim
    if gap > 10:
        recommended = round((no_max_sim + single_min) / 2)
        w(f"The gap between the highest no-match similarity ({no_max_sim:.1f}%) and the lowest correct single-match similarity ({single_min:.1f}%) is **{gap:.1f}pp** — sufficient for reliable thresholding.")
        w(f"**Recommended threshold: {recommended}%** (midpoint of the gap).")
    elif gap > 0:
        w(f"The gap is narrow ({gap:.1f}pp) — thresholding will produce some false positives or false negatives. Consider improving no-match rejection via negative examples or summary refinement.")
    else:
        w(f"No-match similarities overlap with single-match similarities — thresholding alone is insufficient for rejection. Additional signals needed.")
    w("")

    # -- Recommendations --
    w("## Recommendations")
    w("")
    if r1 == n_single:
        w("1. **Single-match retrieval is strong.** All SAs correctly identified at rank 1.")
    else:
        w(f"1. **Refine summaries for failed queries.** {len(failures)} queries did not return the correct SA at rank 1. Review and strengthen the discriminative language in those summaries.")
    if am["coverage_5"] < 0.8:
        w(f"2. **Improve ambiguous query coverage.** Coverage@5 is {am['coverage_5']*100:.1f}% — consider enriching summaries with broader keyword coverage or adding cross-reference terms.")
    else:
        w(f"2. **Ambiguous query coverage is adequate** at {am['coverage_5']*100:.1f}%.")
    if gap > 10:
        w(f"3. **No-match rejection is viable.** A threshold around {recommended}% cleanly separates in-scope from out-of-scope queries.")
    else:
        w("3. **No-match rejection needs work.** Consider adding negative calibration or a two-stage classifier.")
    w("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Two-phase report generation
# ---------------------------------------------------------------------------


def generate_two_phase_report(
    tp_single: dict,
    tp_ambiguous: dict,
    tp_nomatch: dict,
    phase1_source: str = "raw-only vector retrieval",
    summary_source: str = "discriminative",
) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []
    w = lines.append

    w("# SA Retrieval Evaluation Report — Two-Phase (Vector + LLM Selection)")
    w(f"**Date:** {ts}")
    w(f"**Tenant:** {EM_TENANT_ID} | **Context:** {EM_CLASSIFICATION_CONTEXT}")
    w(f"**Phase 1:** {phase1_source} (top-5)")
    w(f"**Phase 2:** LLM selection using {summary_source} summaries")
    w("")

    # Executive summary
    n = tp_single["n"]
    p1 = tp_single["phase1"]
    w("## Executive Summary")
    w("")
    w(f"Phase 1 vector Recall@5: **{p1['recall_5']}/{n} ({p1['recall_5']/n*100:.1f}%)**")
    w(f"LLM selection accuracy: **{tp_single['llm_correct']}/{n} ({tp_single['llm_accuracy']*100:.1f}%)**")
    w(f"LLM accuracy when candidate present: **{tp_single['llm_correct_when_present']}/{tp_single['candidate_present']} ({tp_single['llm_accuracy_when_present']*100:.1f}%)**")
    w(f"Candidate presence rate: **{tp_single['candidate_present']}/{n} ({tp_single['candidate_presence_rate']*100:.1f}%)**")
    w("")

    # Phase 1 vector metrics
    w("## Phase 1: Vector Retrieval (Raw-Only Chunks)")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Recall@1 | {p1['recall_1']}/{n} ({p1['recall_1']/n*100:.1f}%) |")
    w(f"| Recall@3 | {p1['recall_3']}/{n} ({p1['recall_3']/n*100:.1f}%) |")
    w(f"| Recall@5 | {p1['recall_5']}/{n} ({p1['recall_5']/n*100:.1f}%) |")
    w(f"| MRR | {p1['mrr']:.3f} |")
    w("")

    # Phase 2 LLM selection
    w("## Phase 2: LLM Selection Results")
    w("")
    w("### Single-Match Queries")
    w("")
    w("| Query | Expected | Phase 1 Top-5 | LLM Selected | Correct? |")
    w("|-------|----------|---------------|--------------|----------|")
    for q in tp_single["per_query"]:
        top5_str = ", ".join(f"`{s}`" for s in q["phase1_top5"])
        llm_str = f"`{q['llm_selection']}`" if q["llm_selection"] else "(none)"
        correct_str = "Yes" if q["llm_correct"] else "No"
        present_str = " [not in top-5]" if not q["candidate_present"] else ""
        w(f"| {_trunc(q['query'], 55)} | `{q['expected_slug']}`{present_str} | {top5_str} | {llm_str} | {correct_str} |")
    w("")

    # LLM failures
    failures = [q for q in tp_single["per_query"] if not q["llm_correct"]]
    if failures:
        w("### LLM Selection Failures")
        w("")
        for q in failures:
            w(f"**Query:** {q['query']}")
            w(f"- Expected: `{q['expected_slug']}`")
            w(f"- LLM selected: `{q['llm_selection'] or '(none)'}`")
            w(f"- Candidate in Phase 1 top-5: {'Yes' if q['candidate_present'] else 'No'}")
            w(f"- Phase 1 rank: {q['phase1_rank'] or 'not in top-10'}")
            w("")
    else:
        w("### LLM Selection Failures")
        w("")
        w("None — LLM correctly selected all 27 single-match queries.")
        w("")

    # Ambiguous
    w("### Ambiguous Queries — LLM Selection")
    w("")
    w(f"LLM hit rate: **{tp_ambiguous['llm_hits']}/{tp_ambiguous['n']} ({tp_ambiguous['llm_hit_rate']*100:.1f}%)**")
    w("")
    w("| Query | Expected | LLM Selected | Hit? |")
    w("|-------|----------|--------------|------|")
    for q in tp_ambiguous["per_query"]:
        expected_str = ", ".join(f"`{s}`" for s in q["expected_slugs"])
        llm_str = f"`{q['llm_selection']}`" if q["llm_selection"] else "(none)"
        hit_str = "Yes" if q["llm_hit"] else "No"
        w(f"| {_trunc(q['query'], 55)} | {expected_str} | {llm_str} | {hit_str} |")
    w("")

    # No-match
    w("### No-Match Queries — LLM Rejection")
    w("")
    w(f"LLM rejection rate: **{tp_nomatch['llm_rejections']}/{tp_nomatch['n']} ({tp_nomatch['llm_rejection_rate']*100:.1f}%)**")
    w("")
    w("| Query | LLM Selected | Rejected? |")
    w("|-------|--------------|-----------|")
    for q in tp_nomatch["per_query"]:
        llm_str = f"`{q['llm_selection']}`" if q["llm_selection"] else "(none)"
        rej_str = "Yes" if q["llm_rejected"] else "No"
        w(f"| {_trunc(q['query'], 65)} | {llm_str} | {rej_str} |")
    w("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Unified report generation
# ---------------------------------------------------------------------------


def generate_unified_report(
    baseline_single: dict,
    baseline_ambig: dict,
    baseline_nomatch: dict,
    disc_single: dict,
    disc_ambig: dict,
    disc_nomatch: dict,
    tp_single: dict,
    tp_ambig: dict,
    tp_nomatch: dict,
) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []
    w = lines.append

    w("# SA Retrieval Evaluation — Unified Comparison Report")
    w(f"**Date:** {ts}")
    w(f"**Tenant:** {EM_TENANT_ID} | **Context:** {EM_CLASSIFICATION_CONTEXT}")
    w("")

    # Design rationale
    w("## Approach Design Rationale")
    w("")
    w("Three approaches were evaluated for SA retrieval:")
    w("")
    w("1. **Baseline (Raw Descriptions):** Vector search over all ingested chunks (raw + discriminative). No filtering.")
    w("2. **Discriminative (Filtered):** Vector search with client-side filtering to keep only discriminative summary chunks. Hypothesis: better precision from focused content.")
    w("3. **Two-Phase (Vector + LLM):** Phase 1 uses raw-only vector retrieval for candidate recall. Phase 2 uses an LLM with discriminative summaries to select the best match from the top-5 candidates.")
    w("")
    w("**Why two-phase?** Discriminative summaries contain contrastive language (\"Do not use when: use X instead\") that pulls embeddings *closer* together in vector space, hurting retrieval. But this same contrastive structure is ideal for an LLM judge making selection decisions. Since Recall@5 is high for raw vector approaches, the correct SA is almost always in the top-5. Two-phase combines vector recall with LLM precision.")
    w("")

    # Side-by-side comparison
    n = baseline_single["n"]
    p1 = tp_single["phase1"]
    w("## Side-by-Side Comparison")
    w("")
    w("| Metric | Baseline | Discriminative | Two-Phase |")
    w("|--------|----------|----------------|-----------|")
    w(f"| Recall@1 | {baseline_single['recall_1']}/{n} ({baseline_single['recall_1']/n*100:.1f}%) | {disc_single['recall_1']}/{n} ({disc_single['recall_1']/n*100:.1f}%) | Phase 1: {p1['recall_1']}/{n} ({p1['recall_1']/n*100:.1f}%) |")
    w(f"| Recall@3 | {baseline_single['recall_3']}/{n} ({baseline_single['recall_3']/n*100:.1f}%) | {disc_single['recall_3']}/{n} ({disc_single['recall_3']/n*100:.1f}%) | Phase 1: {p1['recall_3']}/{n} ({p1['recall_3']/n*100:.1f}%) |")
    w(f"| Recall@5 | {baseline_single['recall_5']}/{n} ({baseline_single['recall_5']/n*100:.1f}%) | {disc_single['recall_5']}/{n} ({disc_single['recall_5']/n*100:.1f}%) | Phase 1: {p1['recall_5']}/{n} ({p1['recall_5']/n*100:.1f}%) |")
    w(f"| MRR | {baseline_single['mrr']:.3f} | {disc_single['mrr']:.3f} | Phase 1: {p1['mrr']:.3f} |")
    w(f"| LLM Selection Acc. | N/A | N/A | {tp_single['llm_correct']}/{n} ({tp_single['llm_accuracy']*100:.1f}%) |")
    w(f"| LLM Acc. (candidate present) | N/A | N/A | {tp_single['llm_correct_when_present']}/{tp_single['candidate_present']} ({tp_single['llm_accuracy_when_present']*100:.1f}%) |")
    w(f"| Coverage@5 (ambiguous) | {baseline_ambig['coverage_5']*100:.1f}% | {disc_ambig['coverage_5']*100:.1f}% | Phase 1: {tp_ambig['phase1']['coverage_5']*100:.1f}% |")
    w(f"| Ambiguous LLM hit rate | N/A | N/A | {tp_ambig['llm_hits']}/{tp_ambig['n']} ({tp_ambig['llm_hit_rate']*100:.1f}%) |")

    # No-match row
    b_no_max = max(baseline_nomatch["max_sims"]) if baseline_nomatch["max_sims"] else 0
    d_no_max = max(disc_nomatch["max_sims"]) if disc_nomatch["max_sims"] else 0
    w(f"| No-match max similarity | {b_no_max:.1f}% | {d_no_max:.1f}% | Phase 1: {max(tp_nomatch['phase1']['max_sims']):.1f}% |")
    w(f"| No-match LLM rejection | N/A | N/A | {tp_nomatch['llm_rejections']}/{tp_nomatch['n']} ({tp_nomatch['llm_rejection_rate']*100:.1f}%) |")
    w("")

    # Per-approach detail: Baseline
    w("## Approach 1: Baseline (Raw Descriptions)")
    w("")
    w("### Aggregate Metrics")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Recall@1 | {baseline_single['recall_1']}/{n} ({baseline_single['recall_1']/n*100:.1f}%) |")
    w(f"| Recall@5 | {baseline_single['recall_5']}/{n} ({baseline_single['recall_5']/n*100:.1f}%) |")
    w(f"| MRR | {baseline_single['mrr']:.3f} |")
    w(f"| Coverage@5 | {baseline_ambig['coverage_5']*100:.1f}% |")
    w("")
    _append_single_failures(w, baseline_single)

    # Per-approach detail: Discriminative
    w("## Approach 2: Discriminative Summaries (Filtered)")
    w("")
    w("### Aggregate Metrics")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Recall@1 | {disc_single['recall_1']}/{n} ({disc_single['recall_1']/n*100:.1f}%) |")
    w(f"| Recall@5 | {disc_single['recall_5']}/{n} ({disc_single['recall_5']/n*100:.1f}%) |")
    w(f"| MRR | {disc_single['mrr']:.3f} |")
    w(f"| Coverage@5 | {disc_ambig['coverage_5']*100:.1f}% |")
    w("")
    _append_single_failures(w, disc_single)

    # Per-approach detail: Two-Phase
    w("## Approach 3: Two-Phase (Vector + LLM Selection)")
    w("")
    w("### Phase 1: Vector Retrieval (Raw-Only Chunks)")
    w("")
    w("| Metric | Value |")
    w("|--------|-------|")
    w(f"| Recall@1 | {p1['recall_1']}/{n} ({p1['recall_1']/n*100:.1f}%) |")
    w(f"| Recall@5 | {p1['recall_5']}/{n} ({p1['recall_5']/n*100:.1f}%) |")
    w(f"| MRR | {p1['mrr']:.3f} |")
    w("")

    w("### Phase 2: LLM Selection Results")
    w("")
    w("| Query | Expected | Phase 1 Top-5 | LLM Selected | Correct? |")
    w("|-------|----------|---------------|--------------|----------|")
    for q in tp_single["per_query"]:
        top5_str = ", ".join(f"`{s}`" for s in q["phase1_top5"])
        llm_str = f"`{q['llm_selection']}`" if q["llm_selection"] else "(none)"
        correct_str = "Yes" if q["llm_correct"] else "No"
        w(f"| {_trunc(q['query'], 50)} | `{q['expected_slug']}` | {top5_str} | {llm_str} | {correct_str} |")
    w("")

    w("### No-Match LLM Rejection")
    w("")
    w("| Query | LLM Selected | Rejected? |")
    w("|-------|--------------|-----------|")
    for q in tp_nomatch["per_query"]:
        llm_str = f"`{q['llm_selection']}`" if q["llm_selection"] else "(none)"
        rej_str = "Yes" if q["llm_rejected"] else "No"
        w(f"| {_trunc(q['query'], 65)} | {llm_str} | {rej_str} |")
    w("")

    # Recommendation
    w("## Recommendation")
    w("")
    # Determine best approach
    best_r1 = max(baseline_single["recall_1"], disc_single["recall_1"], tp_single["llm_correct"])
    if tp_single["llm_correct"] >= best_r1:
        w("**Two-phase is the recommended approach.** It achieves the highest single-match accuracy by combining vector recall (which surfaces the correct SA in the top-5 almost always) with LLM precision (which uses discriminative summaries to make fine-grained selection decisions). It also provides explicit no-match rejection via the LLM, which threshold-based approaches struggle with.")
    elif baseline_single["recall_1"] >= disc_single["recall_1"]:
        w("**Baseline remains competitive.** If LLM cost or latency is a concern, the baseline vector approach provides strong recall without the additional LLM call. Consider two-phase only for cases where precision at rank 1 is critical.")
    else:
        w("**Discriminative filtering improves precision** but at the cost of recall. Two-phase may offer the best of both worlds if LLM costs are acceptable.")
    w("")

    return "\n".join(lines)


def _append_single_failures(w, single_metrics: dict):
    """Append failure details for single-match queries to report lines."""
    failures = [q for q in single_metrics["per_query"] if q["rank"] != 1]
    if failures:
        w("### Failures (Recall@1 misses)")
        w("")
        for q in failures:
            w(f"**Query:** {q['query']}")
            w(f"- Expected: `{q['expected_slug']}` (rank {q['rank'] or 'not in top-10'})")
            sim_str = f"{q['top1_similarity']:.1f}%" if q["top1_similarity"] is not None else "N/A"
            w(f"- Got top-1: `{q['top1_slug'] or 'none'}` at {sim_str}")
            w("")
    else:
        w("### Failures (Recall@1 misses)")
        w("")
        w("None — all queries returned the correct SA at rank 1.")
        w("")


# ---------------------------------------------------------------------------
# Raw results serialisation
# ---------------------------------------------------------------------------


def _serialize_qr(qr: QueryResult) -> dict:
    d = {
        "query": qr.query,
        "ranked_sas": [asdict(sa) for sa in qr.ranked_sas],
        "error": qr.error,
    }
    if qr.llm_selection is not None or qr.phase1_ranked is not None:
        d["llm_selection"] = qr.llm_selection
        d["phase1_ranked"] = [asdict(sa) for sa in qr.phase1_ranked] if qr.phase1_ranked else None
    return d


def build_raw_results(
    single_results: list[QueryResult],
    ambiguous_results: list[QueryResult],
    nomatch_results: list[QueryResult],
    single_metrics: dict,
    ambiguous_metrics: dict,
    nomatch_metrics: dict,
    approach: str = "baseline",
) -> dict:
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "approach": approach,
        "config": {
            "tenant_id": EM_TENANT_ID,
            "classification_context": EM_CLASSIFICATION_CONTEXT,
            "top_k": RETRIEVAL_TOP_K,
            "em_base_url": EM_BASE_URL,
        },
        "single_match": {
            "results": [_serialize_qr(r) for r in single_results],
            "metrics": {k: v for k, v in single_metrics.items() if k != "per_query"},
            "per_query": single_metrics.get("per_query", []),
        },
        "ambiguous": {
            "results": [_serialize_qr(r) for r in ambiguous_results],
            "metrics": {k: v for k, v in ambiguous_metrics.items() if k != "per_query"},
            "per_query": ambiguous_metrics.get("per_query", []),
        },
        "no_match": {
            "results": [_serialize_qr(r) for r in nomatch_results],
            "metrics": {
                k: v
                for k, v in nomatch_metrics.items()
                if k != "per_query"
            },
            "per_query": nomatch_metrics.get("per_query", []),
        },
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def _print_summary(label: str, single_metrics: dict, ambiguous_metrics: dict, nomatch_metrics: dict):
    """Print a quick console summary for one approach."""
    print(f"\n{'=' * 60}")
    print(f"SA RETRIEVAL EVALUATION SUMMARY — {label}")
    print("=" * 60)
    n = single_metrics["n"]
    print(f"  Recall@1:    {single_metrics['recall_1']}/{n} ({single_metrics['recall_1']/n*100:.1f}%)")
    print(f"  Recall@3:    {single_metrics['recall_3']}/{n} ({single_metrics['recall_3']/n*100:.1f}%)")
    print(f"  Recall@5:    {single_metrics['recall_5']}/{n} ({single_metrics['recall_5']/n*100:.1f}%)")
    print(f"  MRR:         {single_metrics['mrr']:.3f}")
    print(f"  Coverage@5:  {ambiguous_metrics['coverage_5']*100:.1f}%")
    print(f"  Any-hit@3:   {ambiguous_metrics['any_hit_3']}/{ambiguous_metrics['n']}")
    no_max = max(nomatch_metrics["max_sims"]) if nomatch_metrics["max_sims"] else 0
    print(f"  No-match max sim: {no_max:.1f}%")
    print("=" * 60)


def _print_two_phase_summary(tp_single: dict, tp_ambig: dict, tp_nomatch: dict):
    """Print a quick console summary for two-phase approach."""
    print(f"\n{'=' * 60}")
    print("SA RETRIEVAL EVALUATION SUMMARY — Two-Phase")
    print("=" * 60)
    p1 = tp_single["phase1"]
    n = tp_single["n"]
    print(f"  Phase 1 Recall@1: {p1['recall_1']}/{n} ({p1['recall_1']/n*100:.1f}%)")
    print(f"  Phase 1 Recall@5: {p1['recall_5']}/{n} ({p1['recall_5']/n*100:.1f}%)")
    print(f"  Phase 1 MRR:      {p1['mrr']:.3f}")
    print(f"  LLM Accuracy:     {tp_single['llm_correct']}/{n} ({tp_single['llm_accuracy']*100:.1f}%)")
    print(f"  LLM Acc (present):{tp_single['llm_correct_when_present']}/{tp_single['candidate_present']} ({tp_single['llm_accuracy_when_present']*100:.1f}%)")
    print(f"  Ambig LLM hits:   {tp_ambig['llm_hits']}/{tp_ambig['n']} ({tp_ambig['llm_hit_rate']*100:.1f}%)")
    print(f"  No-match rejected:{tp_nomatch['llm_rejections']}/{tp_nomatch['n']} ({tp_nomatch['llm_rejection_rate']*100:.1f}%)")
    print("=" * 60)


def _check_errors(results_tuple):
    """Log any query errors from a (single, ambig, nomatch) results tuple."""
    all_results = results_tuple[0] + results_tuple[1] + results_tuple[2]
    errors = [r for r in all_results if r.error]
    if errors:
        log.warning("%d queries had errors", len(errors))
        for r in errors:
            log.warning("  %s: %s", r.query[:50], r.error)


def _run_baseline(token: str) -> tuple:
    """Run baseline approach. Returns (results_tuple, single_m, ambig_m, nomatch_m)."""
    log.info("Running BASELINE approach (raw-only chunks)")
    results = run_all_queries(token, filter_mode="raw_only")
    _check_errors(results)
    sm = compute_single_metrics(results[0], SINGLE_MATCH_CASES)
    am = compute_ambiguous_metrics(results[1], AMBIGUOUS_CASES)
    nm = compute_nomatch_metrics(results[2], NO_MATCH_CASES)
    _print_summary("Baseline", sm, am, nm)
    return results, sm, am, nm


def _run_discriminative(token: str) -> tuple:
    """Run discriminative approach. Returns (results_tuple, single_m, ambig_m, nomatch_m)."""
    log.info("Running DISCRIMINATIVE approach (filtered)")
    results = run_all_queries(token, filter_mode="discriminative_only")
    _check_errors(results)
    sm = compute_single_metrics(results[0], SINGLE_MATCH_CASES)
    am = compute_ambiguous_metrics(results[1], AMBIGUOUS_CASES)
    nm = compute_nomatch_metrics(results[2], NO_MATCH_CASES)
    _print_summary("Discriminative", sm, am, nm)
    return results, sm, am, nm


def _run_two_phase(token: str, api_key: str, summary_source: str = "discriminative") -> tuple:
    """Run two-phase approach. Returns (results_tuple, tp_single, tp_ambig, tp_nomatch)."""
    log.info("Running TWO-PHASE approach (vector + LLM, %s summaries)", summary_source)
    results = run_all_queries_two_phase(
        token, api_key=api_key, summary_source=summary_source
    )
    _check_errors(results)
    tp_s = compute_two_phase_single_metrics(results[0], SINGLE_MATCH_CASES)
    tp_a = compute_two_phase_ambiguous_metrics(results[1], AMBIGUOUS_CASES)
    tp_n = compute_two_phase_nomatch_metrics(results[2], NO_MATCH_CASES)
    _print_two_phase_summary(tp_s, tp_a, tp_n)
    return results, tp_s, tp_a, tp_n


def _write_approach_outputs(
    suffix: str,
    results_tuple,
    single_m: dict,
    ambig_m: dict,
    nomatch_m: dict,
    report_text: str,
    approach_name: str,
):
    """Write report and raw JSON for a single approach."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    report_path = OUTPUT_DIR / f"eval_report_{suffix}.md"
    report_path.write_text(report_text)
    log.info("Report written to %s", report_path)

    raw_path = OUTPUT_DIR / f"eval_raw_results_{suffix}.json"
    raw = build_raw_results(
        results_tuple[0], results_tuple[1], results_tuple[2],
        single_m, ambig_m, nomatch_m,
        approach=approach_name,
    )
    raw_path.write_text(json.dumps(raw, indent=2))
    log.info("Raw results written to %s", raw_path)

    print(f"\nReport: {report_path}")
    print(f"Raw:    {raw_path}")


def main():
    parser = argparse.ArgumentParser(description="Evaluate SA retrieval quality")
    parser.add_argument("--token", help="EM access token (overrides .env)")
    parser.add_argument(
        "--approach",
        choices=["baseline", "discriminative", "two-phase", "llm-rerank", "all"],
        default="baseline",
        help="Which retrieval approach to evaluate (default: baseline)",
    )
    parser.add_argument(
        "--openai-key",
        help="OpenAI API key for LLM calls (overrides .env, needed for two-phase/llm-rerank)",
    )
    parser.add_argument(
        "--phase1-json",
        action="append",
        help=(
            "Path to saved raw results JSON for llm-rerank (Phase 2 only). "
            "Can be specified multiple times to rerank from different Phase 1 sources."
        ),
    )
    parser.add_argument(
        "--llm-summaries",
        choices=["raw", "discriminative", "both"],
        default="discriminative",
        help=(
            "Which summaries to present to the LLM in Phase 2 "
            "(default: discriminative). 'both' runs Phase 2 twice — once with each."
        ),
    )
    args = parser.parse_args()

    api_key = args.openai_key or LLM_API_KEY
    approach = args.approach

    # EM token is only needed for approaches that do vector retrieval
    token = args.token or EM_ACCESS_TOKEN
    if not token and approach not in ("llm-rerank",):
        print("ERROR: No EM_ACCESS_TOKEN set. Provide via .env or --token flag.")
        raise SystemExit(1)

    total_queries = len(SINGLE_MATCH_CASES) + len(AMBIGUOUS_CASES) + len(NO_MATCH_CASES)
    log.info("Starting SA retrieval evaluation — %d queries, approach=%s", total_queries, approach)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if approach in ("baseline", "all"):
        b_results, b_sm, b_am, b_nm = _run_baseline(token)
        report = generate_report(
            b_sm, b_am, b_nm,
            approach_label="Baseline (Raw Descriptions)",
            filter_mode="raw_only",
        )
        _write_approach_outputs("baseline", b_results, b_sm, b_am, b_nm, report, "baseline")

    if approach in ("discriminative", "all"):
        d_results, d_sm, d_am, d_nm = _run_discriminative(token)
        report = generate_report(
            d_sm, d_am, d_nm,
            approach_label="Discriminative Summaries (Filtered)",
            filter_mode="discriminative_only",
        )
        _write_approach_outputs(
            "discriminative", d_results, d_sm, d_am, d_nm, report, "discriminative"
        )

    # Determine which summary sources to run for LLM-based approaches
    llm_summaries = args.llm_summaries
    summary_sources = ["raw", "discriminative"] if llm_summaries == "both" else [llm_summaries]

    # Track last two-phase results for unified report
    tp_sm = tp_am = tp_nm = None

    if approach in ("two-phase", "all"):
        if not api_key:
            print("ERROR: Two-phase requires an OpenAI API key. Provide via .env or --openai-key.")
            raise SystemExit(1)
        for src in summary_sources:
            tp_results, tp_sm, tp_am, tp_nm = _run_two_phase(token, api_key, summary_source=src)
            report = generate_two_phase_report(
                tp_sm, tp_am, tp_nm,
                phase1_source=f"raw-only vector retrieval, LLM with {src} summaries",
            )
            suffix = f"two_phase_{src}" if len(summary_sources) > 1 else "two_phase"
            _write_approach_outputs(
                suffix, tp_results, tp_sm, tp_am, tp_nm, report, f"two-phase-{src}"
            )

    if approach == "llm-rerank":
        if not api_key:
            print("ERROR: llm-rerank requires an OpenAI API key. Provide via .env or --openai-key.")
            raise SystemExit(1)
        json_paths = args.phase1_json
        if not json_paths:
            print("ERROR: --phase1-json is required for llm-rerank. Provide one or more JSON paths.")
            raise SystemExit(1)

        for json_path_str in json_paths:
            json_path = Path(json_path_str)
            if not json_path.exists():
                print(f"ERROR: Phase 1 JSON not found: {json_path}")
                raise SystemExit(1)

            for src in summary_sources:
                single_rr, ambig_rr, nomatch_rr, phase1_approach = run_llm_rerank_from_json(
                    json_path, api_key=api_key, summary_source=src
                )

                tp_s = compute_two_phase_single_metrics(single_rr, SINGLE_MATCH_CASES)
                tp_a = compute_two_phase_ambiguous_metrics(ambig_rr, AMBIGUOUS_CASES)
                tp_n = compute_two_phase_nomatch_metrics(nomatch_rr, NO_MATCH_CASES)
                _print_two_phase_summary(tp_s, tp_a, tp_n)

                report = generate_two_phase_report(
                    tp_s, tp_a, tp_n,
                    phase1_source=(
                        f"Loaded from {phase1_approach} results ({json_path.name}), "
                        f"LLM with {src} summaries"
                    ),
                )
                suffix = f"llm_rerank_{phase1_approach}_{src}"
                _write_approach_outputs(
                    suffix,
                    (single_rr, ambig_rr, nomatch_rr),
                    tp_s, tp_a, tp_n,
                    report,
                    f"llm-rerank-{phase1_approach}-{src}",
                )

    if approach == "all":
        # Generate unified comparison report
        unified = generate_unified_report(
            b_sm, b_am, b_nm,
            d_sm, d_am, d_nm,
            tp_sm, tp_am, tp_nm,
        )
        unified_path = OUTPUT_DIR / "eval_report_unified.md"
        unified_path.write_text(unified)
        log.info("Unified report written to %s", unified_path)
        print(f"\nUnified: {unified_path}")


if __name__ == "__main__":
    main()
