"""
Hierarchical (Parent-Child) Chunker
===================================
Creates a two-level chunking structure where:
- Parent chunks: Large context windows (e.g., full section/procedure)
- Child chunks: Small, precise chunks for retrieval

This enables:
1. Retrieve child chunk (precise match)
2. Return parent chunk (full context)

Best for: SOPs, procedures, manuals where steps must stay together
"""

from typing import List, Dict, Any
import logging
import re

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class HierarchicalChunker(BaseChunker):
    """
    Hierarchical chunker that creates parent-child chunk relationships.
    
    Returns chunks with metadata indicating their parent, enabling
    context-aware retrieval where you match on child but return parent.
    """
    
    def __init__(self):
        super().__init__()
        # Patterns to detect section/procedure boundaries
        self.section_patterns = [
            r'^#{1,6}\s+',                           # Markdown headers
            r'^\d+\.\s+[A-Z]',                       # Numbered sections: "1. Introduction"
            r'^\d+\.\d+\s+',                         # Sub-sections: "1.1 Purpose"
            r'^[IVXLCDM]+\.\s+',                     # Roman numerals
            r'^(?:Section|Chapter|Part|Procedure)\s+\d+',  # Explicit markers
            r'^(?:Step|Phase)\s+\d+',               # Procedure steps
            r'^[A-Z][A-Z\s]+:?\s*$',                # ALL CAPS HEADERS
        ]
        self.compiled_patterns = [re.compile(p, re.MULTILINE) for p in self.section_patterns]
    
    def chunk_text(
        self, 
        text: str, 
        parent_chunk_size: int = 2000,
        child_chunk_size: int = 500,
        chunk_overlap: int = 100,
        min_chunk_size: int = 100,
        **kwargs
    ) -> List[str]:
        """
        Split text into hierarchical parent-child chunks.
        
        For now, returns flattened child chunks (API compatibility).
        Parent info is logged but not stored in current architecture.
        Future: Return structured data with parent references.
        
        Args:
            text: Text to split
            parent_chunk_size: Maximum size for parent chunks (full sections)
            child_chunk_size: Maximum size for child chunks (retrieval units)
            chunk_overlap: Overlap between child chunks
            min_chunk_size: Minimum chunk size
            **kwargs: Additional parameters
            
        Returns:
            List of child text chunks (flattened for API compatibility)
        """
        # Allow tenant config overrides
        if 'max_chunk_size' in kwargs:
            parent_chunk_size = kwargs['max_chunk_size']
        if 'chunk_overlap' in kwargs:
            chunk_overlap = kwargs['chunk_overlap']
        if 'min_chunk_size' in kwargs:
            min_chunk_size = kwargs['min_chunk_size']
        
        try:
            if not text:
                return []
            
            logger.info(f"HierarchicalChunker: parent_size={parent_chunk_size}, child_size={child_chunk_size}")
            
            # Step 1: Identify sections (potential parent chunks)
            sections = self._split_into_sections(text)
            logger.info(f"Identified {len(sections)} sections")
            
            # Step 2: Create parent chunks from sections
            parent_chunks = self._create_parent_chunks(sections, parent_chunk_size)
            logger.info(f"Created {len(parent_chunks)} parent chunks")
            
            # Step 3: Create child chunks from each parent
            all_child_chunks = []
            for parent_idx, parent in enumerate(parent_chunks):
                children = self._create_child_chunks(
                    parent['text'], 
                    child_chunk_size, 
                    chunk_overlap,
                    min_chunk_size
                )
                
                # Add parent context to each child (as prefix for now)
                parent_header = parent.get('header', '')
                for child in children:
                    # Optionally prepend parent header for context
                    if parent_header and not child.startswith(parent_header):
                        # Add header as context marker
                        contextualized = f"[Section: {parent_header}]\n{child}"
                    else:
                        contextualized = child
                    
                    cleaned = self.clean_chunk(contextualized)
                    if cleaned and len(cleaned) >= min_chunk_size:
                        all_child_chunks.append(cleaned)
            
            logger.info(f"HierarchicalChunker created {len(all_child_chunks)} child chunks")
            return all_child_chunks
            
        except Exception as e:
            logger.error(f"Error in hierarchical chunking: {str(e)}", exc_info=True)
            raise
    
    def _split_into_sections(self, text: str) -> List[Dict[str, Any]]:
        """
        Split text into sections based on headers/patterns.
        
        Returns list of dicts with 'header' and 'content' keys.
        """
        sections = []
        
        # Find all potential section boundaries
        boundaries = []
        for pattern in self.compiled_patterns:
            for match in pattern.finditer(text):
                boundaries.append({
                    'start': match.start(),
                    'end': match.end(),
                    'header': match.group().strip()
                })
        
        # Sort by position
        boundaries.sort(key=lambda x: x['start'])
        
        # Remove overlapping boundaries (keep first)
        filtered_boundaries = []
        last_end = -1
        for b in boundaries:
            if b['start'] >= last_end:
                filtered_boundaries.append(b)
                last_end = b['end']
        
        # Extract sections
        if not filtered_boundaries:
            # No sections found, treat entire text as one section
            return [{'header': '', 'content': text}]
        
        for i, boundary in enumerate(filtered_boundaries):
            # Get content until next boundary or end
            start = boundary['start']
            if i + 1 < len(filtered_boundaries):
                end = filtered_boundaries[i + 1]['start']
            else:
                end = len(text)
            
            content = text[start:end].strip()
            if content:
                sections.append({
                    'header': boundary['header'],
                    'content': content
                })
        
        # Handle content before first boundary
        if filtered_boundaries and filtered_boundaries[0]['start'] > 0:
            preamble = text[:filtered_boundaries[0]['start']].strip()
            if preamble:
                sections.insert(0, {'header': 'Preamble', 'content': preamble})
        
        return sections
    
    def _create_parent_chunks(
        self, 
        sections: List[Dict[str, Any]], 
        max_size: int
    ) -> List[Dict[str, Any]]:
        """
        Create parent chunks by combining small sections or splitting large ones.
        """
        parent_chunks = []
        current_chunk = {'header': '', 'text': '', 'sections': []}
        
        for section in sections:
            section_text = section['content']
            section_header = section['header']
            
            # If section is too large, split it
            if len(section_text) > max_size:
                # Flush current chunk first
                if current_chunk['text']:
                    parent_chunks.append(current_chunk)
                    current_chunk = {'header': '', 'text': '', 'sections': []}
                
                # Split large section into multiple parents
                # Try to split at paragraph boundaries
                paragraphs = section_text.split('\n\n')
                temp_text = ''
                
                for para in paragraphs:
                    if len(temp_text) + len(para) + 2 <= max_size:
                        temp_text = temp_text + '\n\n' + para if temp_text else para
                    else:
                        if temp_text:
                            parent_chunks.append({
                                'header': section_header,
                                'text': temp_text,
                                'sections': [section_header]
                            })
                        temp_text = para
                
                if temp_text:
                    parent_chunks.append({
                        'header': section_header,
                        'text': temp_text,
                        'sections': [section_header]
                    })
            
            # If adding this section would exceed max, flush current
            elif len(current_chunk['text']) + len(section_text) + 2 > max_size:
                if current_chunk['text']:
                    parent_chunks.append(current_chunk)
                current_chunk = {
                    'header': section_header,
                    'text': section_text,
                    'sections': [section_header]
                }
            
            # Add to current chunk
            else:
                if current_chunk['text']:
                    current_chunk['text'] += '\n\n' + section_text
                else:
                    current_chunk['text'] = section_text
                    current_chunk['header'] = section_header
                current_chunk['sections'].append(section_header)
        
        # Don't forget the last chunk
        if current_chunk['text']:
            parent_chunks.append(current_chunk)
        
        return parent_chunks
    
    def _create_child_chunks(
        self, 
        text: str, 
        chunk_size: int, 
        overlap: int,
        min_size: int
    ) -> List[str]:
        """
        Create child chunks from parent text with overlap.
        Tries to split at sentence boundaries.
        """
        if len(text) <= chunk_size:
            return [text] if len(text) >= min_size else []
        
        chunks = []
        
        # Split into sentences
        sentence_endings = re.compile(r'(?<=[.!?])\s+')
        sentences = sentence_endings.split(text)
        
        current_chunk = ''
        
        for sentence in sentences:
            # If adding this sentence exceeds chunk_size
            if len(current_chunk) + len(sentence) + 1 > chunk_size:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                    
                    # Start new chunk with overlap from end of previous
                    if overlap > 0 and len(current_chunk) > overlap:
                        # Find sentence boundary for overlap
                        overlap_text = current_chunk[-overlap:]
                        # Try to start at a sentence boundary
                        sentence_start = overlap_text.find('. ')
                        if sentence_start != -1:
                            overlap_text = overlap_text[sentence_start + 2:]
                        current_chunk = overlap_text + ' ' + sentence
                    else:
                        current_chunk = sentence
                else:
                    current_chunk = sentence
            else:
                current_chunk = current_chunk + ' ' + sentence if current_chunk else sentence
        
        # Don't forget the last chunk
        if current_chunk and len(current_chunk.strip()) >= min_size:
            chunks.append(current_chunk.strip())
        
        return chunks
