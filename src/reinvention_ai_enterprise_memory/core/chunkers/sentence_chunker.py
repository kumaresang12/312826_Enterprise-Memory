"""
Sentence-based Chunker
Chunks text by grouping sentences together
"""

from typing import List
import logging
import re

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class SentenceChunker(BaseChunker):
    """Chunk text by sentences"""
    
    def chunk_text(self, text: str, sentences_per_chunk: int = 10, **kwargs) -> List[str]:
        """
        Split text into chunks based on sentences
        
        Args:
            text: Text to split
            sentences_per_chunk: Number of sentences per chunk
            **kwargs: Additional parameters (ignored)
            
        Returns:
            List of text chunks
        """
        # Allow tenant config override
        if 'sentences_per_chunk' in kwargs:
            sentences_per_chunk = kwargs['sentences_per_chunk']
        try:
            if sentences_per_chunk <= 0:
                raise ValueError("Sentences per chunk must be positive")
            
            if not text:
                return []
            
            # Split into sentences using regex (handles ., !, ?)
            sentence_endings = re.compile(r'(?<=[.!?])\s+')
            sentences = [s.strip() for s in sentence_endings.split(text) if s.strip()]
            
            chunks = []
            for i in range(0, len(sentences), sentences_per_chunk):
                chunk = ' '.join(sentences[i:i + sentences_per_chunk])
                chunk = self.clean_chunk(chunk)
                if chunk:
                    chunks.append(chunk)
            
            logger.info(f"SentenceChunker created {len(chunks)} chunks")
            return chunks
            
        except Exception as e:
            logger.error(f"Error in sentence chunking: {str(e)}", exc_info=True)
            raise
