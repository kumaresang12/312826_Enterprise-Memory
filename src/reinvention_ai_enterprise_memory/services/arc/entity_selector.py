"""
ARC Pipeline — Steps 3 & 4: Entity Identification and LLM Selection

Step 3: Mechanical parsing of chunk metadata to identify unique entities.
Step 4: LLM-based selection of the most relevant entities.
"""

import logging
import json
from dataclasses import dataclass, field

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.services.arc.prompts import SELECTION_SYSTEM_PROMPT

logger = logging.getLogger(__name__)

# Known section vocabularies for validation
SOLUTION_SECTIONS = frozenset({
    "kx_documents", "experts", "experts_deep_link", "offerings",
    "asset_summary", "assets", "industries", "services",
})
ASSET_SECTIONS = frozenset({
    "catalog_links", "client_stories", "benefits", "description",
    "contacts", "solutions", "metadata",
})
ALL_SECTIONS = SOLUTION_SECTIONS | ASSET_SECTIONS


_SNIPPET_MAX_CHARS = 150


@dataclass
class Entity:
    """Represents an identified entity from retrieval chunks."""

    entity_type: str  # "solution" or "asset"
    slug: str
    confidence: float  # max similarity percentage from chunks
    chunk_count: int = 0
    content_types: list[str] = field(default_factory=list)
    top_chunk_snippet: str = ""  # text from the highest-scoring chunk (truncated)
    companion_data: dict | None = None
    companion_summary: str | None = None


@dataclass
class SelectionResult:
    """Result of the entity selection pipeline."""

    entities: list[Entity]
    chunks: list[dict]
    metadata: dict


def _extract_snippet(chunk: dict) -> str:
    """Return a normalised, truncated text snippet from a chunk dict."""
    text = chunk.get("chunk_text") or chunk.get("text", "")
    text = " ".join(text.split())  # collapse whitespace / newlines
    return text[:_SNIPPET_MAX_CHARS]


def identify_entities(chunks: list[dict]) -> list[Entity]:
    """Step 3: Extract unique entities from retrieved chunks.

    Parses source_id from each chunk to determine entity type and slug.
    - source_id starting with 'asset.' → asset entity
    - all others → solution entity

    Content type is extracted from file_name by splitting on '--'.

    Args:
        chunks: List of chunk dicts from Milvus search.

    Returns:
        List of Entity objects sorted by confidence descending.
    """
    entity_map: dict[str, Entity] = {}

    for chunk in chunks:
        metadata_raw = chunk.get("metadata")
        if isinstance(metadata_raw, str):
            try:
                metadata = json.loads(metadata_raw)
            except (json.JSONDecodeError, TypeError, ValueError):
                metadata = {}
        elif isinstance(metadata_raw, dict):
            metadata = metadata_raw
        else:
            metadata = {}

        source_id = (
            chunk.get("source_id")
            or metadata.get("source_id")
            or chunk.get("file_name", "")
            or metadata.get("file_name", "")
        )
        if not source_id:
            continue

        # Determine entity type and slug from source_id.
        # Asset source_ids are prefixed with "asset." (spike format) or
        # "asset--" (production ingestion format).
        if source_id.startswith("asset."):
            entity_type = "asset"
            slug = source_id[len("asset."):]
        elif source_id.startswith("asset--"):
            entity_type = "asset"
            slug = source_id[len("asset--"):]
        else:
            entity_type = "solution"
            slug = source_id

        if not slug:
            continue

        # Extract content type from file_name (e.g., "slug--narrative.txt")
        file_name = chunk.get("file_name") or metadata.get("file_name", "")

        content_type = ""
        if "--" in file_name:
            content_type = file_name.rsplit("--", 1)[1].replace(".txt", "").strip()

        # Group chunks by base entity slug, stripping the --doctype suffix.
        # Source IDs like "accelerate-clinical-solution--evidence" and
        # "accelerate-clinical-solution--narrative" should map to the same
        # entity "accelerate-clinical-solution".  Without this, each doctype
        # variant becomes a separate "entity" and companion lookup fails
        # (companion files are named by base slug, not source_id).
        if entity_type == "solution" and "--" in slug:
            # Extract content type from slug if not already found in file_name
            if not content_type:
                content_type = slug.rsplit("--", 1)[1]
            slug = slug.rsplit("--", 1)[0]

        if not slug:
            continue

        # Get similarity score
        similarity = float(
            chunk.get("similarity_percentage", 0.0)
            or chunk.get("score", 0.0)
            or 0.0
        )
        # If score is 0-1 range, convert to percentage
        if 0 < similarity <= 1.0:
            similarity = similarity * 100

        if slug in entity_map:
            entity = entity_map[slug]
            entity.chunk_count += 1
            if similarity > entity.confidence:
                entity.confidence = similarity
                entity.top_chunk_snippet = _extract_snippet(chunk)
            if content_type and content_type not in entity.content_types:
                entity.content_types.append(content_type)
        else:
            entity_map[slug] = Entity(
                entity_type=entity_type,
                slug=slug,
                confidence=similarity,
                chunk_count=1,
                content_types=[content_type] if content_type else [],
                top_chunk_snippet=_extract_snippet(chunk),
            )

    # Sort by confidence descending
    entities = sorted(entity_map.values(), key=lambda e: e.confidence, reverse=True)
    return entities


def select_entities_llm(
    query: str,
    candidates: list[Entity],
    llm_service: LiteLLMEmbeddingService,
    llm_model: str,
) -> list[str]:
    """Step 4: Use LLM to select the most relevant entities.

    Args:
        query: User's search query.
        candidates: All identified entities from Step 3.
        llm_service: LiteLLM service for LLM calls.
        llm_model: Model name from tenant config.

    Returns:
        List of selected entity slugs. Falls back to top-3 by confidence on failure.
    """
    if not candidates:
        return []

    try:
        # Format candidates for the prompt
        candidate_lines = []
        for entity in candidates:
            line = (
                f"- {entity.slug} (type={entity.entity_type}, "
                f"confidence={entity.confidence:.1f}%, "
                f"chunks={entity.chunk_count})"
            )
            if entity.top_chunk_snippet:
                line += f'\n  "{entity.top_chunk_snippet}"'
            candidate_lines.append(line)
        candidate_text = "\n".join(candidate_lines)

        user_prompt = f"Query: {query}\n\nCandidates:\n{candidate_text}"
        prompt = f"{SELECTION_SYSTEM_PROMPT}\n\n{user_prompt}"

        response = llm_service.generate_llm_response(
            prompt=prompt,
            model=llm_model,
            temperature=0.0,
            max_tokens=300,
        )

        if not response or not response.strip():
            logger.warning("Empty LLM selection response, falling back to score-based")
            return _score_based_fallback(candidates)

        selected_slugs = _parse_selection_response(response, candidates)
        if not selected_slugs:
            logger.warning("No valid entities parsed from LLM response, falling back to score-based")
            return _score_based_fallback(candidates)

        return selected_slugs

    except Exception:
        logger.exception("LLM entity selection failed, falling back to score-based")
        return _score_based_fallback(candidates)


def _parse_selection_response(
    response: str,
    candidates: list[Entity],
) -> list[str]:
    """Parse the LLM selection response and validate against candidates.

    Expected format:
        ENTITIES: slug-a, slug-b

    Returns:
        List of validated entity slugs, or empty list on parse failure.
    """
    valid_slugs = {e.slug for e in candidates}

    for line in response.strip().split("\n"):
        line = line.strip()
        if line.upper().startswith("ENTITIES:"):
            raw_slugs = line.split(":", 1)[1].strip()
            slugs = [s.strip() for s in raw_slugs.split(",") if s.strip()]
            # Validate each slug against candidates
            validated = [s for s in slugs if s in valid_slugs]
            return validated

    return []


def _score_based_fallback(candidates: list[Entity], top_k: int = 3) -> list[str]:
    """Fallback: return top-k entities by confidence score."""
    return [e.slug for e in candidates[:top_k]]
