"""Method One SA Selection Service — Phase 2 of two-phase retrieval.

Given top-N candidate SAs from vector search, uses LLM to select the
single best-matching Standard Approach or reject all candidates.

Based on MEM-2543 spike findings:
- Raw Phase 1 + Raw Phase 2 summaries = 96.3% accuracy
- N=5 candidates is the sweet spot (96.3% candidate presence rate)
- LLM temperature 0.0 for deterministic selection
"""

import logging
from typing import List, Optional

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult
from src.reinvention_ai_enterprise_memory.utils.method_one_summaries import get_sa_summary

logger = logging.getLogger(__name__)

METHOD_ONE_CANDIDATE_LIMIT = 5

SYSTEM_PROMPT = (
    "You are a methodology expert. Given a client request and candidate Standard "
    "Approaches, select the single best match. Reply with ONLY the slug, or \"none\" "
    "if no candidate is a good fit."
)


class MethodOneSASelectionService:
    """Service for Phase 2 LLM-based SA selection from vector search candidates."""

    @staticmethod
    def _deduplicate_candidates(chunks: List[ChunkResult], top_k: int) -> list[str]:
        """Deduplicate chunks by source_id, keep top-K unique SA slugs by score."""
        seen: dict[str, float] = {}
        for chunk in chunks:
            slug = chunk.source_id
            if not slug:
                continue
            if slug not in seen or chunk.similarity_percentage > seen[slug]:
                seen[slug] = chunk.similarity_percentage
        ranked = sorted(seen.items(), key=lambda x: x[1], reverse=True)
        return [slug for slug, _ in ranked[:top_k]]

    @staticmethod
    def _build_user_prompt(query: str, candidate_slugs: list[str]) -> tuple[str, list[str]]:
        """Build the LLM user prompt with candidate summaries.

        Returns (prompt_text, valid_slugs) where valid_slugs are candidates
        that had a summary file available.
        """
        sections = []
        valid_slugs = []
        for slug in candidate_slugs:
            summary = get_sa_summary(slug)
            if not summary:
                logger.warning("No Method One summary for slug '%s' — skipping", slug)
                continue
            sections.append(f"### {slug}\n{summary}")
            valid_slugs.append(slug)

        if not valid_slugs:
            return "", []

        prompt = (
            f"## Client Request\n{query}\n\n"
            "## Candidates\n" + "\n\n".join(sections) + "\n\n"
            "Reply with ONLY the slug of the best match, or \"none\"."
        )
        return prompt, valid_slugs

    @staticmethod
    def _parse_llm_response(raw: str, valid_slugs: list[str]) -> str | None:
        """Parse LLM response into a valid slug or None."""
        cleaned = raw.strip().strip("`").strip('"').strip("'").lower()
        if cleaned == "none":
            return None
        if cleaned in valid_slugs:
            return cleaned
        # Partial match — LLM may return extra text around the slug
        for slug in valid_slugs:
            if slug in cleaned:
                return slug
        logger.warning("LLM returned unrecognised slug: %r (candidates: %s)", raw, valid_slugs)
        return None

    def select_sa(
        self,
        query: str,
        chunks: List[ChunkResult],
        llm_service: LiteLLMEmbeddingService,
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
        candidate_slugs = self._deduplicate_candidates(chunks, METHOD_ONE_CANDIDATE_LIMIT)
        if not candidate_slugs:
            logger.warning("No candidate SAs with source_id found in chunks")
            return None

        logger.info(
            "Method One Phase 2 — candidates: %s",
            ", ".join(candidate_slugs),
        )

        user_prompt, valid_slugs = self._build_user_prompt(query, candidate_slugs)
        if not valid_slugs:
            return None

        full_prompt = f"{SYSTEM_PROMPT}\n\n{user_prompt}"

        try:
            raw_response = llm_service.generate_llm_response(
                prompt=full_prompt,
                model=llm_model,
                temperature=0.0,
                max_tokens=100,
            )
            logger.info("Method One LLM response: %s", raw_response)
        except Exception as e:
            logger.error("Method One LLM selection failed: %s", e, exc_info=True)
            return None

        selected = self._parse_llm_response(raw_response, valid_slugs)
        logger.info("Method One selected SA: %s", selected or "(none)")
        return selected
