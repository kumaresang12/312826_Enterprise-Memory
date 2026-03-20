"""In-memory index over staged JSONL chunks, keyed by (nid, section_type).

Loads methods_prepared.jsonl + deliverables_prepared.jsonl once at init.
Provides fast lookup by nid and section_type without Milvus.
"""

import logging
from collections import defaultdict
from pathlib import Path

from src.configuration.config import STAGING_DIR
from src.schema.models import PreparedChunk
from src.services.ingestion_service import load_prepared_chunks

logger = logging.getLogger(__name__)


class ContentStore:
    """In-memory content lookup from staged JSONL files."""

    def __init__(self, staging_dir: Path | None = None) -> None:
        staging_dir = staging_dir or STAGING_DIR

        # (nid, section_type) -> list[PreparedChunk]
        self._index: dict[tuple[int, str], list[PreparedChunk]] = defaultdict(list)
        # nid -> title
        self._titles: dict[int, str] = {}
        # nid -> set of section_types available
        self._nid_sections: dict[int, set[str]] = defaultdict(set)

        self._load(staging_dir)

    def _load(self, staging_dir: Path) -> None:
        total = 0
        for filename in ("methods_prepared.jsonl", "deliverables_prepared.jsonl"):
            path = staging_dir / filename
            if not path.exists():
                logger.warning("Staging file not found: %s", path)
                continue
            chunks = load_prepared_chunks(path)
            for chunk in chunks:
                key = (chunk.nid, chunk.section_type)
                self._index[key].append(chunk)
                self._titles[chunk.nid] = chunk.title
                self._nid_sections[chunk.nid].add(chunk.section_type)
            total += len(chunks)
        logger.info(
            "ContentStore loaded %d chunks for %d entities", total, len(self._titles)
        )

    def get_chunks(
        self, nid: int, section_type: str | None = None
    ) -> list[PreparedChunk]:
        """Return chunks for a nid, optionally filtered by section_type."""
        if section_type is not None:
            return list(self._index.get((nid, section_type), []))
        # Return all chunks for this nid across all section types
        result = []
        for st in sorted(self._nid_sections.get(nid, [])):
            result.extend(self._index.get((nid, st), []))
        return result

    def get_text(self, nid: int, section_type: str) -> str:
        """Return concatenated text for a nid + section_type."""
        chunks = self._index.get((nid, section_type), [])
        return "\n\n".join(c.text for c in chunks if c.text)

    def get_what_is_it(self, nid: int) -> str:
        """Shortcut for get_text(nid, 'what_is_it')."""
        return self.get_text(nid, "what_is_it")

    def get_title(self, nid: int) -> str:
        """Return the title for a nid."""
        return self._titles.get(nid, "")

    def batch_get_text(
        self, nids: list[int], section_type: str
    ) -> dict[int, str]:
        """Return {nid: text} for multiple nids."""
        return {nid: self.get_text(nid, section_type) for nid in nids}

    def has_content(self, nid: int) -> bool:
        """Return True if any chunks exist for this nid."""
        return nid in self._titles

    @property
    def entity_count(self) -> int:
        return len(self._titles)

    @property
    def chunk_count(self) -> int:
        return sum(len(v) for v in self._index.values())
