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

# Phase 2 SA selection prompt — based on the RIAI-4564 spike's
# IMPROVED_SYSTEM_PROMPT which achieved 91.2% Phase 2 accuracy
# (up from 82% with the original single-sentence prompt).
SYSTEM_PROMPT = """\
You select which Accenture Standard Approach (SA) best matches a client request.

## How to decide

1. Identify the primary domain the client describes (e.g., applications,
   infrastructure, operations, data, security, ERP platform, custom software, etc.).
2. Match domain-specific terms in the request to each candidate's description
   and method inventory.
3. When candidates overlap (e.g., multiple managed services SAs), use these
   discriminators:
   - "application", "app portfolio", "app maintenance" -> Application Managed Services
   - "infrastructure", "cloud", "network", "data center" -> Infrastructure Managed Services
   - "operations", "customer service", "back-office", "process optimization"
     -> Operations Managed Services
   - "unified", "multi-tower", "cross-functional", "single governance"
     -> Unified Approach Managed Services
   - "rehost", "lift and shift", "without code changes" -> Rehosting variant
   - "replatform", "cloud-native", "modernize architecture" -> Replatforming variant
4. If the request is genuinely ambiguous between two candidates and no
   discriminating detail exists, prefer the candidate ranked higher by
   retrieval score.

## Examples

Request: "We need to manage and monitor our cloud servers, network devices,
and data center operations"
Candidates: application-managed-services, infrastructure-managed-services,
operations-managed-services
Answer: infrastructure-managed-services
Reasoning: "cloud servers", "network devices", "data center" are infrastructure
domain terms, not application or business operations terms.

Request: "We want to migrate our legacy Java applications to AWS without
changing the code"
Candidates: application-migration-modernization-rehosting,
application-migration-modernization-replatforming
Answer: application-migration-modernization-rehosting
Reasoning: "without changing the code" means rehosting (lift-and-shift), not
replatforming (which involves architecture changes).

## Response format

Think step by step. On the FINAL line, write ONLY the slug or "none"."""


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
        for index, (slug, score) in enumerate(ranked_candidates, start=1):
            summary = get_sa_summary(slug)
            if not summary:
                logger.warning("No Method One summary for slug '%s' — skipping", slug)
                continue
            # Scores are deliberately omitted from the prompt to avoid biasing
            # the LLM toward higher-scored candidates. The candidates are already
            # presented in rank order; rule 4 in the system prompt tells the LLM
            # to prefer higher-ranked candidates only when genuinely ambiguous.
            sections.append(f"### Candidate {index} (rank {index}): {slug}\n{summary}")
            valid_slugs.append(slug)

        if not valid_slugs:
            return "", []

        prompt = (
            f"## Client Request\n{query}\n\n"
            "## Candidates\n"
            + "\n\n".join(sections)
        )
        return prompt, valid_slugs

    @staticmethod
    def _parse_llm_response(raw: str, valid_slugs: list[str]) -> str | None:
        """Parse LLM response into a valid slug or None.

        The CoT prompt asks the LLM to think step by step and write ONLY
        the slug (or "none") on the final line.  The parser therefore
        extracts the last non-empty line and checks it against valid
        slugs.  Fallback patterns handle cases where the LLM deviates
        from the expected format.
        """
        if not raw:
            return None

        valid_slug_set = set(valid_slugs)

        # Primary strategy: the final non-empty line is the answer.
        # This matches the spike's IMPROVED_SYSTEM_PROMPT response
        # format ("On the FINAL line, write ONLY the slug or none").
        lines = [ln.strip() for ln in raw.strip().splitlines() if ln.strip()]
        candidate_line = lines[-1] if lines else raw

        cleaned = candidate_line.strip().strip("`").strip('"').strip("'").lower()
        if cleaned in {"none", "no match", "no suitable match", "no suitable candidate"}:
            return None
        if cleaned in valid_slug_set:
            return cleaned

        # Fallback: explicit label patterns in case the LLM used a
        # prefix like "selected_sa: ..." or "answer: ..." instead of
        # a bare slug on the final line.
        lowered = raw.strip().lower()
        for pattern in MethodOneSASelectionService._SLUG_LABEL_PATTERNS:
            for match in re.finditer(pattern, lowered):
                candidate = match.group(1)
                if candidate in valid_slug_set:
                    return candidate

        # Last resort: word-boundary slug matches anywhere in the text.
        # Take the last match — in CoT reasoning, the conclusion comes
        # after the comparison of candidates.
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
            logger.warning("LLM returned multiple candidate slugs; selecting last mention: %s", raw[-200:])
            return matched_slugs[-1][1]

        logger.warning("LLM returned unrecognised slug: %r (candidates: %s)", raw[-200:], valid_slugs)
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

        # System and user content are combined into a single user message
        # rather than using separate system/user roles. LiteLLM has known
        # issues with system messages being dropped or mishandled for some
        # providers (e.g. GitHub #7803 for Claude). The single-message
        # approach is reliable across all providers.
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
