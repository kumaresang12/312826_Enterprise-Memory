"""
Fixed-size Chunker with Overlap
Chunks text by character count with configurable overlap
"""

from typing import List
import logging

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class FixedSizeChunker(BaseChunker):
    """Chunk text by fixed size with overlap"""
    
    def chunk_text(self, text: str, chunk_size: int = 500, chunk_overlap: int = 50, **kwargs) -> List[str]:
        """
        Split text into fixed-size chunks with overlap
        
        Args:
            text: Text to split
            chunk_size: Maximum size of each chunk
            chunk_overlap: Number of overlapping characters
            **kwargs: Additional parameters
            
        Returns:
            List of text chunks
        """
        # Allow max_chunk_size as alias for chunk_size
        if 'max_chunk_size' in kwargs:
            chunk_size = kwargs['max_chunk_size']
        try:
            if chunk_size <= 0:
                raise ValueError("Chunk size must be positive")
            
            if chunk_overlap >= chunk_size:
                raise ValueError("Chunk overlap must be less than chunk size")
            
            if not text:
                return []
            
            chunks = []
            start = 0
            
            while start < len(text):
                end = start + chunk_size
                if end > len(text):
                    end = len(text)
                
                chunk = text[start:end]
                chunk = self.clean_chunk(chunk)
                if chunk:
                    chunks.append(chunk)
                
                start += (chunk_size - chunk_overlap)
            
            logger.info(f"FixedSizeChunker created {len(chunks)} chunks")
            return chunks
            
        except Exception as e:
            logger.error(f"Error in fixed-size chunking: {str(e)}", exc_info=True)
            raise
