"""
ARC Pipeline — Step 5: Companion Data Loading

Loads companion JSON files for selected entities, applies section filtering,
asset array truncation, and budget enforcement.

Storage: filesystem-based initially (data/arc/companions/ and data/arc/assets/).
The loader is designed with an abstract interface so future migration to MinIO
is a backend swap, not a rewrite.
"""

import json
import logging
import os
from pathlib import Path

import tiktoken

logger = logging.getLogger(__name__)

# Encoder initialised once at module load for token-based budget enforcement.
# cl100k_base is compatible with Claude and GPT-4 tokenisers.
_enc = tiktoken.get_encoding("cl100k_base")

# Base fields always included (exempt from section filtering)
SOLUTION_BASE_FIELDS = {"name", "slug", "uid", "deep_link"}
ASSET_BASE_FIELDS = {"name", "slug", "em_slug"}

# Fields retained per asset when trimming for synthesis budget.
# build_companion_summary only reads name, is_featured, and category from assets.
# Full per-asset details (catalog_links, contacts, client_stories, etc.) are only
# used by IH's entity normaliser for UI rendering, not by the synthesis LLM.
ASSET_SYNTHESIS_FIELDS = {"name", "is_featured", "category"}

# Default configuration
DEFAULT_COMPANION_DATA_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))),
    "data",
    "arc",
)
COMPANION_DATA_DIR = os.getenv("ARC_COMPANION_DATA_DIR", DEFAULT_COMPANION_DATA_DIR)
COMPANION_BUDGET_TOKENS = int(os.getenv("ARC_COMPANION_BUDGET_TOKENS", "15000"))
ASSETS_TRUNCATE_LIMIT = int(os.getenv("ARC_ASSETS_TRUNCATE_LIMIT", "15"))

# Slug index for asset em_slug lookups (built once at first use)
_asset_slug_index: dict[str, str] | None = None


def _build_asset_slug_index() -> dict[str, str]:
    """Build an index mapping em_slug → filename for fast asset lookups.

    This avoids the spike's full-directory scan on every em_slug fallback.
    """
    index: dict[str, str] = {}
    assets_dir = os.path.join(COMPANION_DATA_DIR, "assets")
    if not os.path.isdir(assets_dir):
        logger.warning("Assets directory not found: %s", assets_dir)
        return index

    for filename in os.listdir(assets_dir):
        if not filename.endswith(".json"):
            continue
        filepath = os.path.join(assets_dir, filename)
        try:
            with open(filepath, encoding="utf-8") as f:
                data = json.load(f)
            em_slug = data.get("em_slug")
            slug = data.get("slug")
            if slug:
                index[slug] = filepath
            if em_slug and em_slug != slug:
                index[em_slug] = filepath
        except Exception:
            logger.debug("Failed to index asset file: %s", filename)

    logger.info("Built asset slug index with %d entries", len(index))
    return index


def _get_asset_slug_index() -> dict[str, str]:
    """Get or build the asset slug index (lazy singleton)."""
    global _asset_slug_index
    if _asset_slug_index is None:
        _asset_slug_index = _build_asset_slug_index()
    return _asset_slug_index


def load_companion(
    slug: str,
    entity_type: str,
    sections: list[str] | None = None,
) -> dict | None:
    """Load and filter companion data for an entity.

    Args:
        slug: Entity identifier (e.g., "advanced-ai").
        entity_type: "solution" or "asset".
        sections: Sections to include.
            None = all sections.
            [] = base fields only.
            ["experts", "assets"] = only those sections.

    Returns:
        Filtered companion dict, or None if file not found.
    """
    data = _load_raw(slug, entity_type)
    if data is None:
        return None

    if sections is not None:
        data = _filter_sections(data, entity_type, sections)

    # Truncate asset arrays within solution companions
    if entity_type == "solution" and "assets" in data:
        data["assets"] = _truncate_assets(data["assets"])

    return data


def _load_raw(slug: str, entity_type: str) -> dict | None:
    """Load raw companion JSON from filesystem."""
    if entity_type == "solution":
        filepath = os.path.join(COMPANION_DATA_DIR, "companions", f"{slug}.json")
        if os.path.isfile(filepath):
            return _read_json(filepath)
        logger.debug("Solution companion not found: %s", slug)
        return None
    elif entity_type == "asset":
        # Direct slug lookup
        filepath = os.path.join(COMPANION_DATA_DIR, "assets", f"{slug}.json")
        if os.path.isfile(filepath):
            return _read_json(filepath)

        # Fallback: em_slug index lookup
        index = _get_asset_slug_index()
        indexed_path = index.get(slug)
        if indexed_path and os.path.isfile(indexed_path):
            return _read_json(indexed_path)

        logger.debug("Asset companion not found: %s", slug)
        return None
    else:
        logger.warning("Unknown entity type: %s", entity_type)
        return None


def _read_json(filepath: str) -> dict | None:
    """Read and parse a JSON file."""
    try:
        with open(filepath, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        logger.exception("Failed to read companion file: %s", filepath)
        return None


def _filter_sections(
    data: dict,
    entity_type: str,
    sections: list[str],
) -> dict:
    """Filter companion data to base fields + requested sections.

    Args:
        data: Raw companion dict.
        entity_type: "solution" or "asset".
        sections: List of section names to include. [] = base fields only.

    Returns:
        Filtered companion dict.
    """
    base_fields = SOLUTION_BASE_FIELDS if entity_type == "solution" else ASSET_BASE_FIELDS
    allowed_keys = base_fields | set(sections)
    return {k: v for k, v in data.items() if k in allowed_keys}


def _truncate_assets(assets: list, limit: int | None = None) -> list:
    """Truncate asset array: featured first, then alphabetical by name.

    Args:
        assets: List of asset dicts from solution companion.
        limit: Max assets to keep. Defaults to ASSETS_TRUNCATE_LIMIT.

    Returns:
        Truncated asset list.
    """
    if limit is None:
        limit = ASSETS_TRUNCATE_LIMIT

    if len(assets) <= limit:
        return assets

    # Sort: featured first, then alphabetical by name
    featured = [a for a in assets if a.get("is_featured")]
    non_featured = [a for a in assets if not a.get("is_featured")]
    non_featured.sort(key=lambda a: a.get("name", "").lower())

    combined = featured + non_featured
    return combined[:limit]


def _trim_assets_for_synthesis(companion_data: dict, entity_type: str) -> dict:
    """Create a lean copy of companion data for synthesis budget calculation.

    For solution companions, the ``assets`` array is trimmed to only the fields
    that ``build_companion_summary`` reads (name, is_featured, category).  This
    reduces the average solution companion from ~25K chars to ~2.6K chars,
    allowing ~15 entities to fit within the budget instead of ~1.

    The original companion_data is not modified — the caller should use this
    copy for budget calculations and ``build_companion_summary``, while
    preserving the full companion_data for IH entity normalisation.

    Asset companions are returned unchanged (already small, avg ~3K chars).
    """
    if entity_type != "solution" or "assets" not in companion_data:
        return companion_data

    trimmed = dict(companion_data)
    trimmed["assets"] = [
        {k: v for k, v in asset.items() if k in ASSET_SYNTHESIS_FIELDS}
        for asset in companion_data["assets"]
    ]
    return trimmed


def _count_tokens(text: str) -> int:
    """Count tokens using cl100k_base encoding (Claude/GPT-4 compatible)."""
    return len(_enc.encode(text))


def enforce_budget(
    entities: list,
    budget_tokens: int | None = None,
) -> list:
    """Enforce companion data budget across all selected entities.

    Uses token-based budgeting against synthesis-trimmed companion data so that:
    - Budget reflects actual LLM context consumption (not JSON structural overhead)
    - Per-asset detail fields (catalog_links, contacts, client_stories) — which
      are only used by IH entity normalisation — do not count against the budget

    When total synthesis tokens exceed the budget:
    1. Reduce the lowest-priority entity (last in list) to base fields only
    2. If still over budget, remove that entity entirely
    3. Repeat until under budget or only one entity remains

    Args:
        entities: List of Entity objects with companion_data populated.
        budget_tokens: Max total tokens. Defaults to COMPANION_BUDGET_TOKENS.

    Returns:
        Entities list (modified in place) after budget enforcement.
    """
    if budget_tokens is None:
        budget_tokens = COMPANION_BUDGET_TOKENS

    def _synthesis_tokens(entity) -> int:
        if not entity.companion_data:
            return 0
        trimmed = _trim_assets_for_synthesis(entity.companion_data, entity.entity_type)
        return _count_tokens(json.dumps(trimmed, ensure_ascii=False))

    def _total_tokens() -> int:
        return sum(_synthesis_tokens(e) for e in entities)

    while _total_tokens() > budget_tokens and len(entities) > 1:
        last = entities[-1]

        if last.companion_data:
            # First try: reduce to base fields only
            base_fields = (
                SOLUTION_BASE_FIELDS if last.entity_type == "solution" else ASSET_BASE_FIELDS
            )
            reduced = {k: v for k, v in last.companion_data.items() if k in base_fields}

            if reduced != last.companion_data:
                last.companion_data = reduced
                if _total_tokens() <= budget_tokens:
                    break

        # Still over budget: remove the entity entirely
        entities.pop()

    return entities


def build_companion_summary(entity_type: str, companion_data: dict) -> str:
    """Pre-render companion data into a text summary for LLM injection.

    Args:
        entity_type: "solution" or "asset".
        companion_data: Filtered companion dict.

    Returns:
        Formatted text summary string.
    """
    if entity_type == "solution":
        return _build_solution_summary(companion_data)
    elif entity_type == "asset":
        return _build_asset_summary(companion_data)
    return ""


def _build_solution_summary(data: dict) -> str:
    """Build text summary for a solution companion."""
    lines = []

    name = data.get("name", "Unknown Solution")
    deep_link = data.get("deep_link", "")
    lines.append(f"## {name}")
    if deep_link:
        lines.append(f"[View in Console]({deep_link})")

    # Experts
    experts = data.get("experts", [])
    if experts:
        lines.append(f"\n**Experts:** {', '.join(experts[:10])}")
    experts_deep_link = data.get("experts_deep_link")
    if experts_deep_link:
        lines.append(f"[All Experts]({experts_deep_link})")

    # KX Documents
    kx_docs = data.get("kx_documents", [])
    if kx_docs:
        lines.append("\n**KX Documents:**")
        for doc in kx_docs[:5]:
            title = doc.get("title", "Untitled")
            url = doc.get("url", "")
            lines.append(f"- {title} ({url})" if url else f"- {title}")

    # Offerings
    offerings = data.get("offerings", [])
    if offerings:
        lines.append(f"\n**Offerings:** {', '.join(offerings)}")

    # Industries
    industries = data.get("industries", [])
    if industries:
        lines.append(f"\n**Industries:** {', '.join(industries)}")

    # Services
    services = data.get("services", [])
    if services:
        lines.append(f"\n**Services:** {', '.join(services)}")

    # Asset summary
    asset_summary = data.get("asset_summary")
    if asset_summary and isinstance(asset_summary, dict):
        total = asset_summary.get("total", 0)
        lines.append(f"\n**Assets:** {total} total")

    # Assets
    assets = data.get("assets", [])
    if assets:
        lines.append("\n**Key Assets:**")
        for asset in assets[:10]:
            asset_name = asset.get("name", "Unnamed")
            featured = " [FEATURED]" if asset.get("is_featured") else ""
            category = asset.get("category", "")
            category_str = f" — {category}" if category else ""
            lines.append(f"- {asset_name}{featured}{category_str}")

    return "\n".join(lines)


def _build_asset_summary(data: dict) -> str:
    """Build text summary for an asset companion."""
    lines = []

    name = data.get("name", "Unknown Asset")
    lines.append(f"## {name}")

    # Metadata line
    metadata = data.get("metadata", {})
    meta_parts = []
    platform = metadata.get("platform")
    if platform:
        meta_parts.append(f"**Platform:** {platform}")
    if metadata.get("is_genai"):
        meta_parts.append("**GenAI:** Yes")
    if metadata.get("is_demo"):
        meta_parts.append("**Demo:** Available")
    if meta_parts:
        lines.append(" | ".join(meta_parts))

    # Catalog links
    catalog_links = data.get("catalog_links", {})
    if catalog_links:
        lines.append("\n**Links:**")
        for key, value in catalog_links.items():
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        label = item.get("label", key)
                        url = item.get("url", "")
                        if url:
                            lines.append(f"- {label}: {url}")
            elif isinstance(value, str) and value:
                lines.append(f"- {key}: {value}")

    # Description
    desc = data.get("description", {})
    if isinstance(desc, dict):
        description_text = desc.get("description") or desc.get("short_description")
        if description_text:
            lines.append(f"\n**Description:** {description_text}")

    # Contacts
    contacts = data.get("contacts", {})
    if contacts:
        lines.append("\n**Contacts:**")
        for role in ["owner", "poc", "sponsor"]:
            contact = contacts.get(role)
            if contact:
                lines.append(f"- {role.upper()}: {contact}")

    # Client stories
    client_stories = data.get("client_stories", [])
    if client_stories:
        lines.append("\n**Client Stories:**")
        for story in client_stories[:5]:
            if isinstance(story, dict):
                title = story.get("title", "Untitled")
                url = story.get("url", "")
                lines.append(f"- {title} ({url})" if url else f"- {title}")
            elif isinstance(story, str):
                lines.append(f"- {story}")

    # Benefits
    benefits = data.get("benefits", [])
    if benefits:
        lines.append("\n**Benefits:**")
        for benefit in benefits[:5]:
            lines.append(f"- {benefit}")

    # Solutions
    solutions = data.get("solutions", [])
    if solutions:
        lines.append(f"\n**Solutions:** {', '.join(str(s) for s in solutions[:10])}")

    return "\n".join(lines)
