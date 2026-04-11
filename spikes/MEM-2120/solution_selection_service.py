"""Phase 3: Solution selection from Enterprise Memory.

Given a user query and a selected Standard Approach, retrieves candidate
solutions from EM via vector search, then uses an LLM to select the
single best-matching solution. The selected solution's pre-built response
JSON is loaded for the final response.

Usage as a module:
    from solution_selection_service import retrieve_and_select_solution
    result = retrieve_and_select_solution(query, sa_slug, sa_summary, token)

Usage as a standalone demo:
    python solution_selection_service.py --token <JWT> --openai-key <KEY> \\
        --query "SAP transformation for energy" --sa-slug sap-core
"""

import argparse
import json
import logging
from dataclasses import dataclass

import requests

from config import (
    EM_ACCESS_TOKEN,
    EM_BASE_URL,
    EM_CLASSIFICATION_CONTEXT,
    EM_LANGUAGE,
    EM_TENANT_ID,
    LLM_API_KEY,
    SA_SUMMARIES_DIR,
    SOLUTION_RESPONSES_DIR,
    SUMMARIES_DIR,
)
from llm_client import call_llm

log = logging.getLogger(__name__)

CANDIDATE_LIMIT = 5
RETRIEVAL_FETCH_K = 30

SYSTEM_PROMPT = (
    "You are a solutions expert. Given a client request, the selected "
    "Standard Approach, and candidate Solutions, select the single best-matching "
    "Solution. Consider both the client's specific needs and how well each "
    "solution aligns with the selected methodology. "
    'Reply with ONLY the slug, or "none" if no candidate is a good fit.'
)


def build_search_query(query: str, sa_slug: str, sa_summary: str = "") -> str:
    """Build a search query optimized for vector retrieval recall.

    The user query is the primary signal — it contains the industry, domain,
    and technology terms that differentiate confusable solutions.  SA context
    is deliberately kept out of the vector search to avoid diluting those
    differentiating terms (e.g. appending "sap core" boosts all SAP variants
    equally, burying the industry-specific match).  SA context is applied in
    the LLM selection phase where reasoning matters.

    If the user query is very short (<40 chars), we append the SA display
    name as a lightweight fallback to add domain context.
    """
    if len(query.strip()) >= 40 or not sa_summary:
        return query

    # Extract SA display name from first line: "Standard Approach: <name>"
    first_line = sa_summary.split("\n", 1)[0]
    sa_name = first_line.replace("Standard Approach:", "").strip()
    if sa_name:
        return f"{query} {sa_name}"

    # Last resort: humanize the slug
    return f"{query} {sa_slug.replace('-', ' ')}"


@dataclass
class RankedSolution:
    slug: str
    similarity: float


@dataclass
class SelectionResult:
    selected_slug: str | None
    candidates: list[RankedSolution]
    response_data: dict | None


def retrieve_chunks(query: str, token: str, top_k: int = RETRIEVAL_FETCH_K) -> list[dict]:
    """Call EM retrieval endpoint and return raw chunks."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "tenant-id": EM_TENANT_ID,
        "classification-context": EM_CLASSIFICATION_CONTEXT,
        "language": EM_LANGUAGE,
    }

    payload = {
        "search_query": query,
        "chunk_limit": top_k,
    }

    resp = requests.post(
        f"{EM_BASE_URL}/v1/retrieval",
        headers=headers,
        json=payload,
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json().get("chunks", [])


def deduplicate_candidates(chunks: list[dict], top_k: int = CANDIDATE_LIMIT) -> list[RankedSolution]:
    """Deduplicate chunks by source_id, keep top-K unique solution slugs by score."""
    seen: dict[str, float] = {}
    for chunk in chunks:
        slug = chunk.get("source_id")
        if not slug:
            continue
        sim = chunk.get("similarity_percentage", 0.0)
        if slug not in seen or sim > seen[slug]:
            seen[slug] = sim

    ranked = sorted(seen.items(), key=lambda x: x[1], reverse=True)
    return [RankedSolution(slug=s, similarity=sim) for s, sim in ranked[:top_k]]


def build_selection_prompt(
    query: str,
    sa_summary: str,
    candidate_slugs: list[str],
) -> tuple[str, list[str]]:
    """Build the LLM user prompt with candidate solution summaries."""
    sections = []
    valid_slugs = []

    for slug in candidate_slugs:
        filepath = SUMMARIES_DIR / f"{slug}.txt"
        if not filepath.exists():
            log.warning("No summary file for solution slug '%s'", slug)
            continue
        summary = filepath.read_text(encoding="utf-8")
        sections.append(f"### {slug}\n{summary}")
        valid_slugs.append(slug)

    if not valid_slugs:
        return "", []

    prompt = (
        f"## Client Request\n{query}\n\n"
        f"## Selected Standard Approach\n{sa_summary}\n\n"
        "## Candidate Solutions\n" + "\n\n".join(sections) + "\n\n"
        'Reply with ONLY the slug of the best match, or "none".'
    )
    return prompt, valid_slugs


def parse_llm_response(raw: str, valid_slugs: list[str]) -> str | None:
    """Parse LLM response into a valid slug or None."""
    cleaned = raw.strip().strip("`").strip('"').strip("'").lower()
    if cleaned == "none":
        return None
    if cleaned in valid_slugs:
        return cleaned
    for slug in valid_slugs:
        if slug in cleaned:
            return slug
    log.warning("LLM returned unrecognised slug: %r (candidates: %s)", raw, valid_slugs)
    return None


def load_response_json(slug: str) -> dict | None:
    """Load pre-built solution response JSON."""
    filepath = SOLUTION_RESPONSES_DIR / f"{slug}.json"
    if not filepath.exists():
        log.warning("No response JSON for slug '%s'", slug)
        return None
    return json.loads(filepath.read_text(encoding="utf-8"))


def retrieve_and_select_solution(
    query: str,
    sa_slug: str,
    sa_summary: str,
    token: str,
    openai_key: str = "",
) -> SelectionResult:
    """Full Phase 3: vector retrieval + LLM selection + response loading.

    Args:
        query: User's natural language query.
        sa_slug: Selected SA slug from Phase 2.
        sa_summary: Full summary text of the selected SA.
        token: EM access token.
        openai_key: LLM API key (falls back to config).

    Returns:
        SelectionResult with selected slug, candidates, and response data.
    """
    # Phase 3a: Vector retrieval
    search_query = build_search_query(query, sa_slug, sa_summary)
    chunks = retrieve_chunks(search_query, token)
    candidates = deduplicate_candidates(chunks)

    if not candidates:
        log.warning("No candidate solutions from vector search")
        return SelectionResult(selected_slug=None, candidates=[], response_data=None)

    log.info(
        "Phase 3 candidates: %s",
        ", ".join(f"{c.slug} ({c.similarity:.1f}%%)" for c in candidates),
    )

    # Phase 3b: LLM selection
    candidate_slugs = [c.slug for c in candidates]
    user_prompt, valid_slugs = build_selection_prompt(query, sa_summary, candidate_slugs)
    if not valid_slugs:
        return SelectionResult(selected_slug=None, candidates=candidates, response_data=None)

    try:
        raw_response = call_llm(
            SYSTEM_PROMPT,
            user_prompt,
            temperature=0.0,
            max_tokens=100,
            api_key=openai_key,
        )
        log.info("Phase 3 LLM response: %s", raw_response)
    except Exception as e:
        log.error("Phase 3 LLM selection failed: %s", e, exc_info=True)
        return SelectionResult(selected_slug=None, candidates=candidates, response_data=None)

    selected = parse_llm_response(raw_response, valid_slugs)
    log.info("Phase 3 selected solution: %s", selected or "(none)")

    # Phase 3c: Load pre-built response JSON
    response_data = load_response_json(selected) if selected else None

    return SelectionResult(
        selected_slug=selected,
        candidates=candidates,
        response_data=response_data,
    )


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    parser = argparse.ArgumentParser(description="Phase 3: Solution selection demo")
    parser.add_argument("--token", help="EM access token")
    parser.add_argument("--openai-key", help="LLM API key")
    parser.add_argument("--query", required=True, help="User query")
    parser.add_argument("--sa-slug", required=True, help="Selected SA slug")
    parser.add_argument("--sa-summary", help="SA summary text (or loads from method_one_summaries)")
    args = parser.parse_args()

    token = args.token or EM_ACCESS_TOKEN
    openai_key = args.openai_key or LLM_API_KEY

    # Load SA summary if not provided
    sa_summary = args.sa_summary
    if not sa_summary:
        sa_summary_path = SA_SUMMARIES_DIR / f"{args.sa_slug}.txt"
        if sa_summary_path.exists():
            sa_summary = sa_summary_path.read_text(encoding="utf-8")
        else:
            sa_summary = f"Standard Approach: {args.sa_slug.replace('-', ' ').title()}"

    result = retrieve_and_select_solution(
        query=args.query,
        sa_slug=args.sa_slug,
        sa_summary=sa_summary,
        token=token,
        openai_key=openai_key,
    )

    print(f"\nSelected solution: {result.selected_slug or '(none)'}")
    print(f"Candidates: {[c.slug for c in result.candidates]}")
    if result.response_data:
        print(f"Solution name: {result.response_data['name']}")
        print(f"Assets: {result.response_data['asset_summary']}")
        print(f"KX documents: {len(result.response_data['kx_documents'])}")


if __name__ == "__main__":
    main()
