"""
LLM Rerank Service
Handles LLM-based chunk reranking.
"""

import json
import logging
import re
from typing import List

from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService
from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult

logger = logging.getLogger(__name__)


class LLMRerankService:
    """Service for reranking retrieved chunks."""

    @staticmethod
    def _chunk_unique_key(chunk: ChunkResult) -> str:
        return f"{chunk.ingestion_id or 'unknown'}::{chunk.chunk_id}"

    @staticmethod
    def _parse_rerank_response(raw_response: str) -> List[str]:
        if not raw_response:
            return []

        candidate_payloads = [raw_response.strip()]

        fenced_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", raw_response, re.IGNORECASE)
        if fenced_match:
            candidate_payloads.append(fenced_match.group(1).strip())

        first_brace = raw_response.find("{")
        last_brace = raw_response.rfind("}")
        if first_brace != -1 and last_brace != -1 and last_brace > first_brace:
            candidate_payloads.append(raw_response[first_brace : last_brace + 1].strip())

        for payload in candidate_payloads:
            if not payload:
                continue
            try:
                parsed = json.loads(payload)
            except (json.JSONDecodeError, TypeError, ValueError):
                continue

            if not isinstance(parsed, dict):
                continue

            ordered_keys = parsed.get("ordered_chunk_keys")
            if ordered_keys is None:
                ordered_keys = parsed.get("ordered_chunk_ids", [])

            if not isinstance(ordered_keys, list):
                continue

            return [str(chunk_key) for chunk_key in ordered_keys if chunk_key is not None]

        return []

    @staticmethod
    def _format_chunks_for_llm(chunks: List[ChunkResult], query: str) -> str:
        sections = [
            "You are a domain-restricted AI assistant.",
            "Use only the retrieved chunks. Do not use external knowledge.",
            f"Search Query: {query}",
            "Retrieved Chunks:",
        ]
        for index, chunk in enumerate(chunks, 1):
            sections.append(
                "\n".join(
                    [
                        f"[Chunk {index}]",
                        f"Chunk Key: {LLMRerankService._chunk_unique_key(chunk)}",
                        f"Chunk ID: {chunk.chunk_id}",
                        f"Ingestion ID: {chunk.ingestion_id or ''}",
                        f"File: {chunk.file_name}",
                        f"Source ID: {chunk.source_id or ''}",
                        f"Relevance Score: {chunk.similarity_percentage:.2f}%",
                        "Content:",
                        chunk.chunk_text,
                    ]
                )
            )
        return "\n\n".join(sections)

    def rerank_chunks(
        self,
        llm_service: LiteLLMEmbeddingService,
        llm_model_name: str,
        query: str,
        chunks: List[ChunkResult],
        top_k: int,
    ) -> List[ChunkResult]:
        if not chunks:
            return []
        logger.info(f"Reranking {len(chunks)} retrieved chunks using LLM model '{llm_model_name}'")
        chunk_keys = [self._chunk_unique_key(chunk) for chunk in chunks]
        rerank_prompt = (
            "You are a relevance reranker for retrieval-augmented generation.\n"
            f"Question: {query}\n"
            "You are given retrieved chunks. Return ONLY valid JSON in this exact shape:"
            " {\"ordered_chunk_keys\": [\"ingestion_id::chunk_id_1\", \"ingestion_id::chunk_id_2\"]}.\n"
            "Include only relevant chunk keys, sorted by highest relevance first.\n\n"
            f"Available Chunk Keys: {chunk_keys}\n\n"
            f"{self._format_chunks_for_llm(chunks, query)}"
        )
        
        try:
            rerank_response = llm_service.generate_llm_response(
                prompt=rerank_prompt,
                model=llm_model_name,
                temperature=0.0,
                max_tokens=512,
            )
            logger.info("Raw LLM Rerank Response: %s", rerank_response)
            ordered_keys = self._parse_rerank_response(rerank_response)
            logger.info("LLM Rerank ordered_chunk_keys: %s", ordered_keys)
            key_to_chunk = {self._chunk_unique_key(chunk): chunk for chunk in chunks}
            ordered_chunks = [key_to_chunk[chunk_key] for chunk_key in ordered_keys if chunk_key in key_to_chunk]
            if not ordered_chunks:
                return chunks[:top_k]

            seen_keys = {self._chunk_unique_key(chunk) for chunk in ordered_chunks}
            remaining_chunks = [
                chunk for chunk in chunks if self._chunk_unique_key(chunk) not in seen_keys
            ]
            merged_chunks = ordered_chunks + remaining_chunks
            return merged_chunks[:top_k]
        except Exception as rerank_error:
            logger.warning("LLM reranking failed, falling back to retrieval order: %s", rerank_error)
            return chunks[:top_k]

