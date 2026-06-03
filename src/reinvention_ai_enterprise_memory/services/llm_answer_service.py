"""
LLM Answer Service
Handles final answer generation from retrieved/reranked chunks.
"""

import logging
from typing import List, Optional

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult

logger = logging.getLogger(__name__)


class LLMAnswerService:
    """Service for generating final LLM answer from chunks and optional companion data."""

    @staticmethod
    def _build_synthesis_prompt(
        chunks: List[ChunkResult],
        search_query: str,
        total_results: int,
        companion_summaries: Optional[List[str]] = None,
    ) -> str:
        has_companions = bool(companion_summaries)

        if has_companions:
            context_description = (
                "The context contains two types of information:\n"
                "1. COMPANION DATA: Structured reference data including catalog links, demo URLs, "
                "contact emails, and client stories for Accenture solutions and assets. "
                "This is the authoritative source for URLs, links, and contact information.\n"
                "2. RETRIEVED DOCUMENTS: Prose content from solution and asset documents "
                "describing capabilities, approaches, and evidence."
            )
        else:
            context_description = (
                "You MUST answer the user's question using ONLY the information explicitly "
                "available in the retrieved documents provided below."
            )

        prompt = f"""You are a domain-restricted AI assistant.

{context_description}

Strict Rules:
- Do NOT use prior knowledge.
- Do NOT use general world knowledge.
- Do NOT infer beyond what is written.
- Do NOT assume missing information.
- Do NOT fabricate details.
- Do NOT provide examples unless explicitly present in the context.
- Do NOT add external context.

If the provided context does not contain sufficient information to answer the question, respond exactly with:

"The retrieved documents do not contain sufficient information to answer this question."

Your response must:
- Be professional and precise.
- Be directly grounded in the provided context.
- Contain no references to document numbers.
- Contain no meta commentary.
- Avoid phrases like "based on my knowledge" or "generally speaking".
Answer only what is supported by the context.

Search Query: {search_query}
Total Results Found: {total_results}
Retrieved Documents: {len(chunks)}
---
"""

        if has_companions:
            prompt += "COMPANION DATA (Authoritative Reference — URLs, links, contacts, client stories):\n"
            for summary in companion_summaries:
                prompt += summary.strip()
                prompt += "\n---\n"
            prompt += "\n"

        if chunks:
            prompt += "RETRIEVED DOCUMENTS (Prose Content — capabilities, approaches, evidence):\n"
            for idx, chunk in enumerate(chunks, 1):
                prompt += f"\n[Document {idx}]\n"
                prompt += f"File: {chunk.file_name}\n"
                if chunk.source_id:
                    prompt += f"Source: {chunk.source_id}\n"
                if chunk.topic_name:
                    prompt += f"Topic: {chunk.topic_name}\n"
                prompt += f"Relevance Score: {chunk.similarity_percentage:.2f}%\n"
                prompt += f"Content:\n{chunk.chunk_text}\n"
                prompt += "\n---\n"

        instructions = "\nInstructions:\n- Provide a clear and direct answer to the user's question.\n"
        if has_companions:
            instructions += (
                "- For URLs, demo links, contacts, or client stories: use the COMPANION DATA section.\n"
                "- For capabilities, methodology, or approach: use the RETRIEVED DOCUMENTS section.\n"
            )
        instructions += (
            "- Synthesize information across all provided context when needed.\n"
            "- Do not mention document numbers in your final answer.\n"
            "- Keep the response concise but complete.\n"
            "- If definitions are involved, explain clearly.\n"
            "- If multiple perspectives exist, summarize them clearly."
        )
        prompt += instructions

        return prompt

    def generate_answer(
        self,
        llm_service: LiteLLMEmbeddingService,
        llm_model_name: str,
        query: str,
        chunks: List[ChunkResult],
        total_results: Optional[int] = None,
        companion_summaries: Optional[List[str]] = None,
    ) -> Optional[str]:
        if not chunks and not companion_summaries:
            return None

        final_total_results = total_results if total_results is not None else len(chunks)
        answer_prompt = self._build_synthesis_prompt(
            chunks, query, final_total_results, companion_summaries
        )
        try:
            return llm_service.generate_llm_response(
                prompt=answer_prompt,
                model=llm_model_name,
                temperature=0.7,
                max_tokens=8192,
            )
        except Exception as answer_error:
            logger.error("Failed to generate final LLM response: %s", answer_error, exc_info=True)
            return None
