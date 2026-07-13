"""
Paragraph-based Chunker
Chunks text by grouping paragraphs together
"""

from typing import List
import logging

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class ParagraphChunker(BaseChunker):
    """Chunk text by paragraphs"""

    def chunk_text(
        self,
        text: str,
        paragraphs_per_chunk: int = 5,
        max_chunk_size: int = 1000,
        min_chunk_size: int = 100,
        chunk_overlap: int = 0,
        **kwargs  # noqa: ARG002 - accepts extra tenant config params for forward-compatibility
    ) -> List[str]:
        """
        Split text into chunks based on paragraphs, respecting size constraints.

        Args:
            text: Text to split
            paragraphs_per_chunk: Number of paragraphs per chunk (used as initial grouping hint)
            max_chunk_size: Maximum chunk size in characters
            min_chunk_size: Minimum chunk size in characters (smaller chunks are merged)
            chunk_overlap: Number of characters to overlap between chunks
            **kwargs: Additional parameters (e.g. sentences_per_chunk, similarity_threshold)

        Returns:
            List of text chunks
        """
        try:
            if paragraphs_per_chunk <= 0:
                raise ValueError("Paragraphs per chunk must be positive")

            if not text:
                return []

            # Split into paragraphs
            paragraphs = [p for p in text.split('\n') if p.strip()]

            # Build chunks by grouping paragraphs, respecting max_chunk_size
            chunks = []
            current_chunk = ""
            para_count = 0

            for para in paragraphs:
                # If a single paragraph exceeds max_chunk_size, split it into sentences
                if len(para) > max_chunk_size:
                    # Split oversized paragraph by sentences
                    sentences = [s.strip() for s in para.replace('! ', '!|').replace('? ', '?|').replace('. ', '.|').split('|') if s.strip()]
                    for sentence in sentences:
                        # If even a single sentence is too long, force it into chunks
                        if len(sentence) > max_chunk_size:
                            # Split into fixed-size chunks
                            for i in range(0, len(sentence), max_chunk_size):
                                chunk_part = sentence[i:i + max_chunk_size]
                                if current_chunk:
                                    chunks.append(current_chunk)
                                chunks.append(chunk_part)
                                current_chunk = ""
                                para_count = 0
                        else:
                            candidate = (current_chunk + ' ' + sentence) if current_chunk else sentence
                            if current_chunk and len(candidate) > max_chunk_size:
                                chunks.append(current_chunk)
                                current_chunk = sentence
                                para_count = 1
                            else:
                                current_chunk = candidate
                                para_count += 1
                    continue
                
                candidate = (current_chunk + '\n' + para) if current_chunk else para

                # If adding this paragraph exceeds max size or paragraph count, finalize current chunk
                if current_chunk and (len(candidate) > max_chunk_size or para_count >= paragraphs_per_chunk):
                    chunks.append(current_chunk)
                    current_chunk = para
                    para_count = 1
                else:
                    current_chunk = candidate
                    para_count += 1

            if current_chunk:
                chunks.append(current_chunk)

            # Merge chunks that are below min_chunk_size with adjacent chunks
            merged_chunks = []
            carry = ""
            for chunk in chunks:
                if carry:
                    combined = carry + '\n' + chunk
                    # Only merge if it won't exceed max_chunk_size
                    if len(combined) <= max_chunk_size:
                        chunk = combined
                        carry = ""
                    else:
                        # Carry is small but merging would overflow; keep carry as-is
                        merged_chunks.append(carry)
                        carry = ""
                if len(chunk) < min_chunk_size:
                    carry = chunk
                else:
                    merged_chunks.append(chunk)
            # Append any remaining carry to the last chunk or as its own chunk
            if carry:
                if merged_chunks and len(merged_chunks[-1]) + 1 + len(carry) <= max_chunk_size:
                    merged_chunks[-1] = merged_chunks[-1] + '\n' + carry
                else:
                    merged_chunks.append(carry)

            # Apply overlap
            if chunk_overlap > 0 and len(merged_chunks) > 1:
                overlapped = [merged_chunks[0]]
                for i in range(1, len(merged_chunks)):
                    prev = merged_chunks[i - 1]
                    overlap_text = prev[-chunk_overlap:] if len(prev) > chunk_overlap else prev
                    # Start overlap at a word boundary
                    space_idx = overlap_text.find(' ')
                    if space_idx != -1 and space_idx < len(overlap_text) - 1:
                        overlap_text = overlap_text[space_idx + 1:]
                    overlapped.append(overlap_text + '\n' + merged_chunks[i])
                merged_chunks = overlapped

            # Clean chunks
            final_chunks = []
            for chunk in merged_chunks:
                cleaned = self.clean_chunk(chunk)
                if cleaned:
                    final_chunks.append(cleaned)

            logger.info(f"ParagraphChunker created {len(final_chunks)} chunks")
            return final_chunks

        except Exception as e:
            logger.error(f"Error in paragraph chunking: {str(e)}", exc_info=True)
            raise
 