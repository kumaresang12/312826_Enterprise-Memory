"""Post-retrieval entity selection and companion data loading."""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

from config import ASSET_CATALOG_PATH, COMPANIONS_DIR
from llm_client import call_llm

log = logging.getLogger(__name__)

CANDIDATE_LIMIT = 5

# Base fields that are always included regardless of section filtering
SOLUTION_BASE_FIELDS = {"name", "slug", "uid", "deep_link"}
ASSET_BASE_FIELDS = {"name", "slug", "em_slug"}

# Filterable sections per entity type
SOLUTION_SECTIONS = {"kx_documents", "experts", "experts_deep_link", "offerings", "asset_summary", "assets", "industries", "services"}
ASSET_SECTIONS = {"catalog_links", "client_stories", "benefits", "description", "contacts", "solutions", "metadata"}

SELECTION_SYSTEM_PROMPT = """You are selecting which companion data files and sections to load for a user query about Accenture enterprise solutions and assets.

You are given a list of candidate entities identified from retrieval. Each has a slug, type (solution/asset), confidence score, chunk count, and content types hit.

Your job:
1. Select the entities whose companion data is relevant to the user's query. Prefer fewer, highly relevant entities over many marginal ones. Consider confidence and chunk count as signals of retrieval depth.
2. Select which data sections are relevant to this query.

Available sections for SOLUTION companions: kx_documents, experts, experts_deep_link, offerings, asset_summary, assets, industries, services
Available sections for ASSET files: catalog_links, client_stories, benefits, description, contacts, solutions, metadata

Output format (exactly two lines):
ENTITIES: slug-a, slug-b
SECTIONS: section-a, section-b, section-c

Rules:
- Be selective about entities. Loading too many wastes context that the synthesis LLM needs for reasoning.
- Select sections based on what the user is asking about. A demo query needs assets/catalog_links. A contacts query needs experts/contacts. A general query may need most sections.
- If the user asks about a specific entity by name and it's in the candidate list, always include it.
- Output ONLY the two lines. No explanation."""


@dataclass
class Entity:
    entity_type: str  # "solution" or "asset"
    slug: str
    confidence: float
    chunk_count: int = 0
    content_types: list[str] = field(default_factory=list)
    companion_data: dict | None = None

    def __getitem__(self, key: str):
        return getattr(self, key)


@dataclass
class SelectionResult:
    entities: list[Entity]
    chunks: list[dict]
    metadata: dict


def deduplicate_candidates(chunks: list[dict], top_k: int = CANDIDATE_LIMIT) -> list[dict]:
    """Deduplicate chunks by source_id, keep top-K by best similarity."""
    seen: dict[str, float] = {}
    for chunk in chunks:
        slug = chunk.get("source_id")
        if not slug:
            continue
        sim = chunk.get("similarity_percentage", 0.0)
        if slug not in seen or sim > seen[slug]:
            seen[slug] = sim

    ranked = sorted(seen.items(), key=lambda x: x[1], reverse=True)
    return [{"slug": s, "similarity": sim} for s, sim in ranked[:top_k]]


def identify_entities(chunks: list[dict]) -> list[Entity]:
    """Identify unique entities from chunk metadata with chunk counts and content types."""
    entity_map: dict[str, Entity] = {}

    for chunk in chunks:
        source_id = chunk.get("source_id", "")
        file_name = chunk.get("file_name", "")
        sim = chunk.get("similarity_percentage", 0.0)

        if source_id.startswith("asset."):
            slug = source_id.replace("asset.", "", 1)
            etype = "asset"
        else:
            slug = source_id
            etype = "solution"

        if slug not in entity_map:
            entity_map[slug] = Entity(entity_type=etype, slug=slug, confidence=sim, chunk_count=1)
        else:
            entity_map[slug].confidence = max(entity_map[slug].confidence, sim)
            entity_map[slug].chunk_count += 1

        if etype == "asset":
            if "asset" not in entity_map[slug].content_types:
                entity_map[slug].content_types.append("asset")
        else:
            # Extract content type from filename for solution entities
            if "--" in file_name:
                content_type = file_name.rsplit("--", 1)[1].replace(".txt", "")
                if content_type not in entity_map[slug].content_types:
                    entity_map[slug].content_types.append(content_type)

    # Sort by confidence descending — return ALL entities, no top-K cutoff
    entities = sorted(entity_map.values(), key=lambda e: e.confidence, reverse=True)
    return entities


def filter_companion_sections(data: dict, entity_type: str, sections: list[str] | None) -> dict:
    """Filter companion data to only include base fields and requested sections.

    Args:
        data: The full companion JSON dict.
        entity_type: "solution" or "asset".
        sections: List of section names to keep. None means keep everything (fallback).
                  Empty list [] means base fields only (used by budget trimming).

    Returns:
        Filtered dict with base fields + requested sections only.
    """
    if sections is None:
        return data

    base_fields = SOLUTION_BASE_FIELDS if entity_type == "solution" else ASSET_BASE_FIELDS
    allowed_sections = set(sections)

    filtered = {}
    for key, value in data.items():
        if key in base_fields:
            filtered[key] = value
        elif key in allowed_sections:
            filtered[key] = value

    return filtered


def parse_selection_response(response: str, candidates: list[Entity]) -> tuple[list[str], list[str]]:
    """Parse LLM selection response into entity slugs and section names.

    Returns (entity_slugs, section_names). On parse failure, returns ([], []).
    """
    entity_slugs: list[str] = []
    section_names: list[str] = []

    for line in response.strip().split("\n"):
        line = line.strip()
        if line.upper().startswith("ENTITIES:"):
            raw = line.split(":", 1)[1].strip()
            entity_slugs = [s.strip() for s in raw.split(",") if s.strip()]
        elif line.upper().startswith("SECTIONS:"):
            raw = line.split(":", 1)[1].strip()
            section_names = [s.strip() for s in raw.split(",") if s.strip()]

    # Validate entity slugs against candidate list
    valid_slugs = {e.slug for e in candidates}
    entity_slugs = [s for s in entity_slugs if s in valid_slugs]

    # Validate section names against known vocabulary
    valid_sections = SOLUTION_SECTIONS | ASSET_SECTIONS
    section_names = [s for s in section_names if s in valid_sections]

    return entity_slugs, section_names


def load_companion(slug: str, entity_type: str = "solution") -> dict | None:
    """Load companion data for an entity."""
    from config import ASSET_FILES_DIR

    if entity_type == "solution":
        path = COMPANIONS_DIR / f"{slug}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        log.warning("No companion JSON for solution '%s'", slug)
        return None

    if entity_type == "asset":
        path = ASSET_FILES_DIR / f"{slug}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
        # Fallback: search by em_slug in asset files directory
        if ASSET_FILES_DIR.exists():
            for asset_path in ASSET_FILES_DIR.glob("*.json"):
                try:
                    data = json.loads(asset_path.read_text(encoding="utf-8"))
                    if data.get("em_slug") == slug:
                        return data
                except (json.JSONDecodeError, KeyError):
                    continue
        log.warning("No asset file for '%s'", slug)
        return None

    return None


def select_entities(
    query: str,
    chunks: list[dict],
    *,
    use_llm: bool = True,
    top_k: int = CANDIDATE_LIMIT,
    api_key: str = "",
) -> SelectionResult:
    """Full selection pipeline: identify entities, LLM-select, load & filter companions.

    Args:
        query: User query (for LLM selection context)
        chunks: Retrieved chunks from EM
        use_llm: Whether to use LLM for entity selection
        top_k: Max entities to return (kept for backward compat; LLM decides selection)
        api_key: Optional LLM API key override

    Returns:
        SelectionResult with entities (including companion data) and metadata.
    """
    from config import ASSETS_TRUNCATE_LIMIT, COMPANION_BUDGET_CHARS

    entities = identify_entities(chunks)
    content_types: list[str] = []
    for e in entities:
        content_types.extend(e.content_types)
    content_types = sorted(set(content_types))

    if not entities:
        return SelectionResult(
            entities=[],
            chunks=chunks,
            metadata={"selection_method": "none", "content_types_hit": []},
        )

    # --- LLM-driven selection ---
    selected_slugs: list[str] | None = None
    section_names: list[str] | None = None
    selection_method = "score_based"

    if use_llm and len(entities) > 0:
        try:
            candidate_text = "\n".join(
                f"- {e.slug} (type={e.entity_type}, confidence={e.confidence:.1f}%, "
                f"chunks={e.chunk_count}, content_types={e.content_types})"
                for e in entities
            )
            response = call_llm(
                SELECTION_SYSTEM_PROMPT,
                f"Query: {query}\n\nCandidates:\n{candidate_text}",
                temperature=0.0,
                max_tokens=300,
                api_key=api_key,
            )
            selected_slugs, section_names = parse_selection_response(response, entities)
            if not section_names:
                section_names = None  # LLM didn't specify sections — load all
            if selected_slugs:
                selection_method = "llm"
                log.info("LLM selection: entities=%s, sections=%s", selected_slugs, section_names)
            else:
                # LLM returned no valid entities — fall back
                selected_slugs = None
                section_names = None
        except Exception as exc:
            log.warning("LLM selection failed: %s. Falling back to top-3.", exc)
            selected_slugs = None
            section_names = None

    # Fallback: top 3 entities, all sections
    if selected_slugs is None:
        selected_slugs = [e.slug for e in entities[:3]]
        section_names = None  # None = keep everything

    # Build selected entity list preserving LLM ordering
    slug_to_entity = {e.slug: e for e in entities}
    selected: list[Entity] = [slug_to_entity[s] for s in selected_slugs if s in slug_to_entity]

    # --- Load companion data and apply section filtering ---
    for entity in selected:
        companion = load_companion(entity.slug, entity.entity_type)
        if companion is not None:
            companion = filter_companion_sections(companion, entity.entity_type, section_names)
        entity.companion_data = companion

    # --- Truncate oversized asset arrays ---
    for entity in selected:
        if entity.companion_data and entity.entity_type == "solution":
            assets = entity.companion_data.get("assets")
            if isinstance(assets, list) and len(assets) > ASSETS_TRUNCATE_LIMIT:
                # Featured first (if flagged), then alphabetical by name
                featured = [a for a in assets if a.get("is_featured")]
                non_featured = sorted(
                    [a for a in assets if not a.get("is_featured")],
                    key=lambda a: a.get("name", ""),
                )
                entity.companion_data["assets"] = (featured + non_featured)[:ASSETS_TRUNCATE_LIMIT]

    # --- Post-load budget check ---
    def _total_chars() -> int:
        return sum(
            len(json.dumps(e.companion_data, default=str))
            for e in selected
            if e.companion_data
        )

    while _total_chars() > COMPANION_BUDGET_CHARS and len(selected) > 1:
        # Reduce lowest-priority (last) entity to base fields only
        last = selected[-1]
        if last.companion_data:
            trimmed = filter_companion_sections(last.companion_data, last.entity_type, [])
            if last.companion_data != trimmed:
                last.companion_data = trimmed
                if _total_chars() <= COMPANION_BUDGET_CHARS:
                    break
        # Still over budget — remove the entity entirely
        selected.pop()

    return SelectionResult(
        entities=selected,
        chunks=chunks,
        metadata={
            "selection_method": selection_method,
            "content_types_hit": content_types,
            "total_candidates": len(entities),
            "selected_sections": section_names,
            "budget_chars": _total_chars(),
        },
    )
