"""
Base Chunker Interface
Abstract base class for all text chunking strategies
"""

from abc import ABC, abstractmethod
from typing import List


class BaseChunker(ABC):
    """Abstract base class for text chunkers"""
    
    @abstractmethod
    def chunk_text(self, text: str, **kwargs) -> List[str]:
        """
        Split text into chunks
        
        Args:
            text: Text to split
            **kwargs: Additional chunking parameters
            
        Returns:
            List of text chunks
        """
        pass
    
    def clean_chunk(self, chunk: str) -> str:
        """
        Clean whitespace and special characters from chunk
        
        Args:
            chunk: Text chunk to clean
            
        Returns:
            Cleaned chunk
        """
        return chunk.strip().replace("n\u00a0 \u00a0", "").replace("\u00a0", " ")
