"""
Meaningful Chunker
Chunks text by semantic boundaries (paragraphs, headings, sections)
Attempts to preserve document structure and meaning
"""

from typing import List
import logging
import re

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class MeaningfulChunker(BaseChunker):
    """Chunk text by semantic/meaningful boundaries"""
    
    def chunk_text(self, text: str, max_chunk_size: int = 1000, min_chunk_size: int = 100, **kwargs) -> List[str]:
        """
        Split text into meaningful chunks based on structure
        
        Args:
            text: Text to split
            max_chunk_size: Maximum chunk size
            min_chunk_size: Minimum chunk size
            **kwargs: Additional parameters (ignored)
            
        Returns:
            List of text chunks
        """
        try:
            if not text:
                return []
            
            # Split by double newlines (paragraph boundaries)
            sections = text.split('\n\n')
            
            chunks = []
            current_chunk = []
            current_size = 0
            
            for section in sections:
                section = section.strip()
                if not section:
                    continue
                
                section_size = len(section)
                
                # If section itself is too large, split it
                if section_size > max_chunk_size:
                    # Flush current chunk if any
                    if current_chunk:
                        chunk_text = '\n\n'.join(current_chunk)
                        chunk_text = self.clean_chunk(chunk_text)
                        if chunk_text:
                            chunks.append(chunk_text)
                        current_chunk = []
                        current_size = 0
                    
                    # Split large section by sentences
                    sentences = re.split(r'(?<=[.!?])\s+', section)
                    temp_chunk = []
                    temp_size = 0
                    
                    for sentence in sentences:
                        sentence = sentence.strip()
                        if not sentence:
                            continue
                        
                        if temp_size + len(sentence) > max_chunk_size and temp_chunk:
                            chunk_text = ' '.join(temp_chunk)
                            chunk_text = self.clean_chunk(chunk_text)
                            if chunk_text:
                                chunks.append(chunk_text)
                            temp_chunk = []
                            temp_size = 0
                        
                        temp_chunk.append(sentence)
                        temp_size += len(sentence)
                    
                    if temp_chunk:
                        chunk_text = ' '.join(temp_chunk)
                        chunk_text = self.clean_chunk(chunk_text)
                        if chunk_text:
                            chunks.append(chunk_text)
                
                # Section fits, add to current chunk
                elif current_size + section_size <= max_chunk_size:
                    current_chunk.append(section)
                    current_size += section_size
                
                # Current chunk is full, start new chunk
                else:
                    if current_chunk:
                        chunk_text = '\n\n'.join(current_chunk)
                        chunk_text = self.clean_chunk(chunk_text)
                        if chunk_text:
                            chunks.append(chunk_text)
                    
                    current_chunk = [section]
                    current_size = section_size
            
            # Add remaining chunk
            if current_chunk:
                chunk_text = '\n\n'.join(current_chunk)
                chunk_text = self.clean_chunk(chunk_text)
                if chunk_text:
                    chunks.append(chunk_text)
            
            logger.info(f"MeaningfulChunker created {len(chunks)} chunks")
            return chunks
            
        except Exception as e:
            logger.error(f"Error in meaningful chunking: {str(e)}", exc_info=True)
            raise
