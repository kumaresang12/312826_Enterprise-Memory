"""Loader for Method One SA raw summary text files.

Loads the 27 Standard Approach summary .txt files from the
data/method_one_summaries directory and caches them in memory.
Each file is keyed by its stem (slug), e.g. 'sap-core' -> full text.
"""

import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_SUMMARIES_DIR = Path(__file__).resolve().parent.parent / "data" / "method_one_summaries"

_cache: dict[str, str] | None = None


def get_sa_summaries() -> dict[str, str]:
    """Return a slug -> full summary text mapping, loaded once and cached."""
    global _cache
    if _cache is not None:
        return _cache

    summaries: dict[str, str] = {}
    if not _SUMMARIES_DIR.exists():
        logger.error("Method One summaries directory not found: %s", _SUMMARIES_DIR)
        _cache = summaries
        return summaries

    for f in _SUMMARIES_DIR.glob("*.txt"):
        summaries[f.stem] = f.read_text(encoding="utf-8")

    logger.info("Loaded %d Method One SA summaries from %s", len(summaries), _SUMMARIES_DIR)
    _cache = summaries
    return summaries


def get_sa_summary(slug: str) -> str | None:
    """Return the full summary text for a given SA slug, or None."""
    return get_sa_summaries().get(slug)


_PLANS_DIR = Path(__file__).resolve().parent.parent / "data" / "method_one_plans"


def get_sa_plan(slug: str) -> list[dict]:
    """Return the plan steps list for a given SA slug from its JSON file, or empty list."""
    if not slug:
        return []
    plan_file = _PLANS_DIR / f"{slug}.json"
    if not plan_file.exists():
        logger.warning("Method One plan file not found for slug '%s': %s", slug, plan_file)
        return []
    try:
        import json
        data = json.loads(plan_file.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        logger.warning("Plan file for '%s' is not a JSON array, returning empty", slug)
        return []
    except Exception as e:
        logger.error("Failed to load plan file for '%s': %s", slug, e, exc_info=True)
        return []
