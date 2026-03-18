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
    
    def chunk_text(self, text: str, paragraphs_per_chunk: int = 5, **kwargs) -> List[str]:
        """
        Split text into chunks based on paragraphs
        
        Args:
            text: Text to split
            paragraphs_per_chunk: Number of paragraphs per chunk
            **kwargs: Additional parameters (ignored)
            
        Returns:
            List of text chunks
        """
        # Allow tenant config override
        if 'paragraphs_per_chunk' in kwargs:
            paragraphs_per_chunk = kwargs['paragraphs_per_chunk']
        try:
            if paragraphs_per_chunk <= 0:
                raise ValueError("Paragraphs per chunk must be positive")
            
            if not text:
                return []
            
            # Split into paragraphs
            paragraphs = [p for p in text.split('\n') if p.strip()]
            
            chunks = []
            for i in range(0, len(paragraphs), paragraphs_per_chunk):
                chunk = '\n'.join(paragraphs[i:i + paragraphs_per_chunk])
                chunk = self.clean_chunk(chunk)
                if chunk:
                    chunks.append(chunk)
            
            logger.info(f"ParagraphChunker created {len(chunks)} chunks")
            return chunks
            
        except Exception as e:
            logger.error(f"Error in paragraph chunking: {str(e)}", exc_info=True)
            raise
