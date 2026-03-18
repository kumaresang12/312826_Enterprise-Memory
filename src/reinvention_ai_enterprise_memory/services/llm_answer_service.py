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
    """Service for generating final LLM answer from chunks."""

    @staticmethod
    def _format_chunks_for_llm(chunks: List[ChunkResult], search_query: str, total_results: int) -> str:
        prompt = f"""You are a domain-restricted AI assistant.

                    You MUST answer the user's question using ONLY the information explicitly available in the retrieved documents provided below.

                    Strict Rules:
                    - Do NOT use prior knowledge.
                    - Do NOT use general world knowledge.
                    - Do NOT infer beyond what is written.
                    - Do NOT assume missing information.
                    - Do NOT fabricate details.
                    - Do NOT provide examples unless explicitly present in the documents.
                    - Do NOT add external context.

                    If the retrieved documents do not contain sufficient information to answer the question, respond exactly with:

                    "The retrieved documents do not contain sufficient information to answer this question."

                    Your response must:
                    - Be professional and precise.
                    - Be directly grounded in the retrieved content.
                    - Contain no references to document numbers.
                    - Contain no meta commentary.
                    - Avoid phrases like "based on my knowledge" or "generally speaking".
                    Answer only what is supported by the documents.

                    Search Query: {search_query}
                    Total Results Found: {total_results}
                    Retrieved Documents: {len(chunks)}
                    ---
                    RETRIEVED DOCUMENTS:
                    """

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

        prompt += """
                Instructions:
                - Provide a clear and direct answer to the user's question.
                - Synthesize information across documents when needed.
                - Do not mention document numbers in your final answer.
                - Keep the response concise but complete.
                - If definitions are involved, explain clearly.
                - If multiple perspectives exist, summarize them clearly."""

        return prompt

    def generate_answer(
        self,
        llm_service: LiteLLMEmbeddingService,
        llm_model_name: str,
        query: str,
        chunks: List[ChunkResult],
        total_results: Optional[int] = None,
    ) -> Optional[str]:
        if not chunks:
            return None

        final_total_results = total_results if total_results is not None else len(chunks)
        answer_prompt = self._format_chunks_for_llm(chunks, query, final_total_results)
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
