"""Method One SA Selection Service — Phase 2 of two-phase retrieval.

Given top-N candidate SAs from vector search, uses LLM to select the
single best-matching Standard Approach or reject all candidates.

Based on MEM-2543 spike findings:
- Raw Phase 1 + Raw Phase 2 summaries = 96.3% accuracy
- N=5 candidates is the sweet spot (96.3% candidate presence rate)
- LLM temperature 0.0 for deterministic selection
"""

import logging
import re
from typing import TYPE_CHECKING, List, Optional

from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult
from src.reinvention_ai_enterprise_memory.utils.method_one_summaries import get_sa_summary

if TYPE_CHECKING:
    from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

logger = logging.getLogger(__name__)

METHOD_ONE_CANDIDATE_LIMIT = 5

SYSTEM_PROMPT = (
    "You are a methodology expert selecting the best Standard Approach (SA). "
    "Disambiguate carefully when candidates seem similar by prioritizing direct alignment "
    "to the client request scope, deliverable intent, and constraints. "
    "Only choose from the provided candidates. If none is a strong fit, return \"none\". "
    "Output format is strict: return ONLY a single slug or \"none\"."
)


class MethodOneSASelectionService:
    """Service for Phase 2 LLM-based SA selection from vector search candidates."""

    _SLUG_LABEL_PATTERNS = (
        r"(?im)^\s*(?:selected(?:_sa)?|best(?:_match)?|chosen(?:_sa)?|slug|answer)\s*[:=-]\s*([a-z0-9][a-z0-9_-]*)\b",
        r"(?im)^\s*(?:-\s*)?([a-z0-9][a-z0-9_-]*)\s*$",
    )

    @staticmethod
    def _deduplicate_candidates(chunks: List[ChunkResult], top_k: int) -> list[tuple[str, float]]:
        """Deduplicate chunks by source_id, keep top-K unique SA slugs by score."""
        seen: dict[str, float] = {}
        for chunk in chunks:
            slug = chunk.source_id
            if not slug:
                continue
            if slug not in seen or chunk.similarity_percentage > seen[slug]:
                seen[slug] = chunk.similarity_percentage
        ranked = sorted(seen.items(), key=lambda x: x[1], reverse=True)
        return ranked[:top_k]

    @staticmethod
    def _build_user_prompt(query: str, ranked_candidates: list[tuple[str, float]]) -> tuple[str, list[str]]:
        """Build the LLM user prompt with candidate summaries.

        Returns (prompt_text, valid_slugs) where valid_slugs are candidates
        that had a summary file available.
        """
        sections = []
        valid_slugs = []
        ranked_listing = []
        included_index = 0
        for slug, score in ranked_candidates:
            summary = get_sa_summary(slug)
            if not summary:
                logger.warning("No Method One summary for slug '%s' — skipping", slug)
                continue
            included_index += 1
            ranked_listing.append(f"{included_index}. {slug} (similarity={score:.2f}%)")
            sections.append(
                f"### Candidate {included_index}: {slug}\nSimilarity: {score:.2f}%\nSummary: {summary}"
            )
            valid_slugs.append(slug)

        if not valid_slugs:
            return "", []

        prompt = (
            f"## Client Request\n{query}\n\n"
            "## Ranked Candidates\n"
            + "\n".join(ranked_listing)
            + "\n\n"
            + "## Candidate Summaries\n"
            + "\n\n".join(sections)
            + "\n\n"
            + "## Selection Rules\n"
            + "1. Choose exactly one slug from the ranked candidates if it is a clear fit.\n"
            + "2. Prefer the candidate that best matches requested outcome and scope.\n"
            + "3. If no candidate is sufficiently aligned, reply with none.\n"
            + "4. Do not explain. Return ONLY the slug or none."
        )
        return prompt, valid_slugs

    @staticmethod
    def _parse_llm_response(raw: str, valid_slugs: list[str]) -> str | None:
        """Parse LLM response into a valid slug or None."""
        if not raw:
            return None

        valid_slug_set = set(valid_slugs)

        cleaned = raw.strip().strip("`").strip('"').strip("'").strip()
        lowered = cleaned.lower()

        if lowered in {"none", "no match", "no suitable match", "no suitable candidate"}:
            return None

        if lowered in valid_slug_set:
            return lowered

        # Prefer explicit decision labels when the model adds explanation text.
        for pattern in MethodOneSASelectionService._SLUG_LABEL_PATTERNS:
            for match in re.finditer(pattern, lowered):
                candidate = match.group(1)
                if candidate in valid_slug_set:
                    return candidate

        # Fallback to safe boundary matches in verbose/multiline output.
        matched_slugs: list[tuple[int, str]] = []
        for slug in valid_slugs:
            match = re.search(rf"(?<![a-z0-9_-]){re.escape(slug)}(?![a-z0-9_-])", lowered)
            if match:
                matched_slugs.append((match.start(), slug))

        if len(matched_slugs) == 1:
            return matched_slugs[0][1]

        if "none" in lowered and not matched_slugs:
            return None

        if matched_slugs:
            matched_slugs.sort(key=lambda item: item[0])
            logger.warning("LLM returned multiple candidate slugs; selecting first mention: %s", cleaned)
            return matched_slugs[0][1]

        logger.warning("LLM returned unrecognised slug: %r (candidates: %s)", raw, valid_slugs)
        return None

    def select_sa(
        self,
        query: str,
        chunks: List[ChunkResult],
        llm_service: "LiteLLMEmbeddingService",
        llm_model: str,
    ) -> Optional[str]:
        """Select the best SA from retrieval candidates using LLM.

        Args:
            query: The original user search query.
            chunks: Retrieved chunks from Phase 1 vector search.
            llm_service: LiteLLM service for LLM calls.
            llm_model: Model name for the LLM call.

        Returns:
            The selected SA slug, or None if no match / LLM says "none".
        """
        ranked_candidates = self._deduplicate_candidates(chunks, METHOD_ONE_CANDIDATE_LIMIT)
        if not ranked_candidates:
            logger.warning("No candidate SAs with source_id found in chunks")
            return None

        logger.info(
            "Method One Phase 2 — candidates: %s",
            ", ".join([slug for slug, _ in ranked_candidates]),
        )

        user_prompt, valid_slugs = self._build_user_prompt(query, ranked_candidates)
        if not valid_slugs:
            return None

        full_prompt = f"{SYSTEM_PROMPT}\n\n{user_prompt}"

        try:
            raw_response = llm_service.generate_llm_response(
                prompt=full_prompt,
                model=llm_model,
                temperature=0.0,
                max_tokens=2000,
            )
            logger.info("Method One LLM response: %s", raw_response)
        except Exception as e:
            logger.error("Method One LLM selection failed: %s", e, exc_info=True)
            return None

        selected = self._parse_llm_response(raw_response, valid_slugs)
        logger.info("Method One selected SA: %s", selected or "(none)")
        return selected
