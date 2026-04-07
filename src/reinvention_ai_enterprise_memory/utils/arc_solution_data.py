"""Loader for ARC solution summary text files and response JSON files.

Loads the 147 solution summary .txt files from data/arc_summaries
and the ~134 solution response .json files from data/arc_solution.
Each file is keyed by its stem (slug), e.g. 'art-of-reinvention' -> full text.
"""

import json
import logging
from pathlib import Path

logger = logging.getLogger(__name__)

_SUMMARIES_DIR = Path(__file__).resolve().parent.parent / "data" / "arc_summaries"
_SOLUTIONS_DIR = Path(__file__).resolve().parent.parent / "data" / "arc_solution"

_summaries_cache: dict[str, str] | None = None


def get_arc_summaries() -> dict[str, str]:
    """Return a slug -> full summary text mapping, loaded once and cached."""
    global _summaries_cache
    if _summaries_cache is not None:
        return _summaries_cache

    summaries: dict[str, str] = {}
    if not _SUMMARIES_DIR.exists():
        logger.error("ARC summaries directory not found: %s", _SUMMARIES_DIR)
        _summaries_cache = summaries
        return summaries

    for f in _SUMMARIES_DIR.glob("*.txt"):
        summaries[f.stem] = f.read_text(encoding="utf-8")

    logger.info("Loaded %d ARC solution summaries from %s", len(summaries), _SUMMARIES_DIR)
    _summaries_cache = summaries
    return summaries


def get_arc_summary(slug: str) -> str | None:
    """Return the full summary text for a given solution slug, or None."""
    return get_arc_summaries().get(slug)


def get_arc_solution(slug: str) -> dict | None:
    """Return the solution response JSON for a given slug, or None if missing."""
    if not slug:
        return None
    solution_file = _SOLUTIONS_DIR / f"{slug}.json"
    if not solution_file.exists():
        logger.warning("ARC solution JSON not found for slug '%s': %s", slug, solution_file)
        return None
    try:
        data = json.loads(solution_file.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
        logger.warning("Solution file for '%s' is not a JSON object, returning None", slug)
        return None
    except Exception as e:
        logger.error("Failed to load solution file for '%s': %s", slug, e, exc_info=True)
        return None
