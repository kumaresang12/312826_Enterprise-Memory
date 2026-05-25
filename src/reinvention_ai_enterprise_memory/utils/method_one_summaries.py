"""Loaders for Method One SA data files.

Loads summaries, plans, and selection guides from the data/ directory.
Each loader caches its data in memory on first access.
"""

import json
import logging
from pathlib import Path
from typing import cast

logger = logging.getLogger(__name__)

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"

_caches: dict[str, dict[str, str | list]] = {}


def _load_text_dir(name: str) -> dict[str, str]:
    """Load all .txt files from data/{name}/ into a slug -> text mapping. Cached."""
    if name in _caches:
        return cast(dict[str, str], _caches[name])

    directory = _DATA_DIR / name
    result: dict[str, str] = {}
    if not directory.exists():
        logger.error("Data directory not found: %s", directory)
    else:
        for f in directory.glob("*.txt"):
            result[f.stem] = f.read_text(encoding="utf-8")
        logger.info("Loaded %d files from %s", len(result), directory)

    _caches[name] = result
    return result


def _load_json_dir(name: str) -> dict[str, list]:
    """Load all .json files from data/{name}/ into a slug -> list mapping. Cached."""
    if name in _caches:
        return cast(dict[str, list], _caches[name])

    directory = _DATA_DIR / name
    result: dict[str, list] = {}
    if not directory.exists():
        logger.error("Data directory not found: %s", directory)
    else:
        for f in directory.glob("*.json"):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    result[f.stem] = data
                else:
                    logger.warning("File %s is not a JSON array, skipping", f)
            except Exception as e:
                logger.error("Failed to load %s: %s", f, e, exc_info=True)
        logger.info("Loaded %d files from %s", len(result), directory)

    _caches[name] = result
    return result


def get_sa_summary(slug: str) -> str | None:
    """Return the full summary text for a given SA slug, or None."""
    return _load_text_dir("method_one_summaries").get(slug)


def get_sa_plan(slug: str) -> list[dict]:
    """Return the deduplicated plan steps for a given SA slug, or empty list."""
    return _load_json_dir("method_one_plans").get(slug, [])


def get_selection_guide(slug: str) -> str | None:
    """Return the selection guide text for a given SA slug, or None."""
    return _load_text_dir("selection_guides").get(slug)
