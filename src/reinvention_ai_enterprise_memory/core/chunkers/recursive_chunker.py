"""
Recursive Chunker
Implements recursive text splitting with multiple separators.
Splits text using progressively finer separators until chunks meet size requirements.
"""

from typing import List, Optional
import logging

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)

# Default separators ordered from coarsest to finest
DEFAULT_SEPARATORS = ["\n\n", "\n", ". ", ", ", " ", ""]


class RecursiveChunker(BaseChunker):
    """
    Recursive text chunker that splits text using multiple separators.
    
    Starts with the coarsest separator (e.g., double newlines for paragraphs)
    and recursively splits with finer separators until chunks meet size requirements.
    This preserves semantic structure better than fixed-size chunking.
    """
    
    def __init__(self, separators: Optional[List[str]] = None):
        """
        Initialize the recursive chunker.
        
        Args:
            separators: List of separators ordered from coarsest to finest.
                       Defaults to ["\n\n", "\n", ". ", ", ", " ", ""]
        """
        super().__init__()
        self.separators = separators or DEFAULT_SEPARATORS
    
    def chunk_text(
        self, 
        text: str, 
        chunk_size: int = 1000, 
        chunk_overlap: int = 200,
        min_chunk_size: int = 100,
        **kwargs
    ) -> List[str]:
        """
        Split text recursively using hierarchical separators.
        
        Args:
            text: Text to split
            chunk_size: Maximum target chunk size in characters
            chunk_overlap: Number of characters to overlap between chunks
            min_chunk_size: Minimum chunk size (smaller chunks are merged)
            **kwargs: Additional parameters
            
        Returns:
            List of text chunks
        """
        # Allow tenant config overrides
        if 'max_chunk_size' in kwargs:
            chunk_size = kwargs['max_chunk_size']
        if 'chunk_overlap' in kwargs:
            chunk_overlap = kwargs['chunk_overlap']
        if 'min_chunk_size' in kwargs:
            min_chunk_size = kwargs['min_chunk_size']
        try:
            if not text:
                return []
            
            logger.info(f"RecursiveChunker: chunk_size={chunk_size}, overlap={chunk_overlap}")
            
            # Recursively split the text
            raw_chunks = self._split_text(
                text=text,
                separators=self.separators,
                chunk_size=chunk_size
            )
            
            # Merge small chunks and apply overlap
            final_chunks = self._merge_and_overlap(
                chunks=raw_chunks,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
                min_chunk_size=min_chunk_size
            )
            
            # Clean chunks
            cleaned_chunks = []
            for chunk in final_chunks:
                cleaned = self.clean_chunk(chunk)
                if cleaned and len(cleaned) >= min_chunk_size:
                    cleaned_chunks.append(cleaned)
            
            logger.info(f"RecursiveChunker created {len(cleaned_chunks)} chunks")
            return cleaned_chunks
            
        except Exception as e:
            logger.error(f"Error in recursive chunking: {str(e)}", exc_info=True)
            raise
    
    def _split_text(
        self,
        text: str,
        separators: List[str],
        chunk_size: int
    ) -> List[str]:
        """
        Recursively split text using hierarchical separators.
        
        Args:
            text: Text to split
            separators: List of separators (coarsest first)
            chunk_size: Target chunk size
            
        Returns:
            List of split text segments
        """
        # Base case: no more separators, return text as-is
        if not separators:
            return [text] if text else []
        
        separator = separators[0]
        remaining_separators = separators[1:]
        
        # Split by current separator
        if separator:
            splits = text.split(separator)
        else:
            # Empty separator means character-level split
            splits = list(text)
        
        chunks = []
        current_chunk = ""
        
        for i, split in enumerate(splits):
            # Add separator back (except for first piece and character-level)
            piece = split if (i == 0 or not separator) else separator + split
            
            # If adding this piece exceeds chunk_size
            if len(current_chunk) + len(piece) > chunk_size:
                # Save current chunk if not empty
                if current_chunk:
                    # If current chunk is still too large, recurse with finer separators
                    if len(current_chunk) > chunk_size and remaining_separators:
                        chunks.extend(self._split_text(
                            current_chunk, 
                            remaining_separators, 
                            chunk_size
                        ))
                    else:
                        chunks.append(current_chunk)
                
                # Start new chunk with current piece
                # If piece itself is too large, recurse
                if len(piece) > chunk_size and remaining_separators:
                    chunks.extend(self._split_text(
                        piece, 
                        remaining_separators, 
                        chunk_size
                    ))
                    current_chunk = ""
                else:
                    current_chunk = piece
            else:
                current_chunk += piece
        
        # Don't forget the last chunk
        if current_chunk:
            if len(current_chunk) > chunk_size and remaining_separators:
                chunks.extend(self._split_text(
                    current_chunk, 
                    remaining_separators, 
                    chunk_size
                ))
            else:
                chunks.append(current_chunk)
        
        return chunks
    
    def _merge_and_overlap(
        self,
        chunks: List[str],
        chunk_size: int,
        chunk_overlap: int,
        min_chunk_size: int
    ) -> List[str]:
        """
        Merge small chunks and create overlapping chunks.
        
        Args:
            chunks: List of text chunks
            chunk_size: Target chunk size
            chunk_overlap: Number of characters to overlap
            min_chunk_size: Minimum chunk size for merging
            
        Returns:
            List of merged and overlapped chunks
        """
        if not chunks:
            return []
        
        # First, merge chunks that are too small
        merged = []
        current = ""
        
        for chunk in chunks:
            if len(current) + len(chunk) <= chunk_size:
                current = current + (" " if current else "") + chunk
            else:
                if current:
                    merged.append(current)
                current = chunk
        
        if current:
            merged.append(current)
        
        # Apply overlap if specified
        if chunk_overlap <= 0 or len(merged) <= 1:
            return merged
        
        overlapped = []
        for i, chunk in enumerate(merged):
            if i == 0:
                overlapped.append(chunk)
            else:
                # Get overlap from previous chunk
                prev_chunk = merged[i - 1]
                overlap_text = prev_chunk[-chunk_overlap:] if len(prev_chunk) > chunk_overlap else prev_chunk
                
                # Find a good break point in the overlap (prefer sentence/word boundary)
                overlap_text = self._find_clean_overlap(overlap_text)
                
                # Prepend overlap to current chunk
                overlapped.append(overlap_text + chunk)
        
        return overlapped
    
    def _find_clean_overlap(self, text: str) -> str:
        """
        Find a clean starting point for overlap text (sentence or word boundary).
        
        Args:
            text: Overlap text to clean
            
        Returns:
            Cleaned overlap text starting at a boundary
        """
        # Try to find sentence boundary
        for sep in [". ", "! ", "? ", "\n"]:
            idx = text.find(sep)
            if idx != -1 and idx < len(text) - 2:
                return text[idx + len(sep):]
        
        # Try to find word boundary
        idx = text.find(" ")
        if idx != -1 and idx < len(text) - 1:
            return text[idx + 1:]
        
        return text
