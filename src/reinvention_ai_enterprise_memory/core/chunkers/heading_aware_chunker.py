"""
Heading-Aware Chunker
=====================
Parses document structure based on headings (H1, H2, H3, etc.)
and creates chunks that respect the document hierarchy.

Supports:
- Markdown headers (#, ##, ###)
- Numbered sections (1., 1.1, 1.1.1)
- Word/DOCX style headings
- ALL CAPS HEADERS

Best for: RFPs, SOPs, policies, manuals with clear section structure
"""

from typing import List, Dict, Any, Optional, Tuple
import logging
import re

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class HeadingAwareChunker(BaseChunker):
    """
    Chunks text based on heading structure, keeping sections intact.
    
    Each chunk represents a complete section with its heading,
    split only if the section exceeds max_chunk_size.
    """
    
    def __init__(self):
        super().__init__()
        # Heading patterns with levels (lower = higher level heading)
        self.heading_patterns = [
            # Markdown style
            (r'^#{1}\s+(.+)$', 1),                    # # H1
            (r'^#{2}\s+(.+)$', 2),                    # ## H2
            (r'^#{3}\s+(.+)$', 3),                    # ### H3
            (r'^#{4,6}\s+(.+)$', 4),                  # #### H4+
            
            # Numbered sections
            (r'^(\d+)\.\s+([A-Z].+)$', 1),            # 1. Section
            (r'^(\d+\.\d+)\s+(.+)$', 2),              # 1.1 Subsection
            (r'^(\d+\.\d+\.\d+)\s+(.+)$', 3),         # 1.1.1 Sub-subsection
            (r'^(\d+\.\d+\.\d+\.\d+)\s+(.+)$', 4),    # 1.1.1.1 Deep section
            
            # Roman numerals
            (r'^([IVXLCDM]+)\.\s+(.+)$', 1),          # I. Section
            (r'^([IVXLCDM]+\.[IVXLCDM]+)\s+(.+)$', 2),# I.I Subsection
            
            # Explicit markers
            (r'^(?:Section|Chapter|Part)\s+(\d+)[:\s]+(.+)$', 1),
            (r'^(?:Article|Clause)\s+(\d+)[:\s]+(.+)$', 2),
            
            # ALL CAPS (likely headers)
            (r'^([A-Z][A-Z\s]{5,}):?\s*$', 2),        # ALL CAPS HEADERS
            
            # Procedure steps (treated as lower-level)
            (r'^(?:Step|Phase)\s+(\d+)[:\s]+(.*)$', 3),
        ]
    
    def chunk_text(
        self, 
        text: str, 
        chunk_size: int = 1000,
        max_chunk_size: int = 1500,
        min_chunk_size: int = 100,
        include_heading_in_chunk: bool = True,
        **kwargs
    ) -> List[str]:
        """
        Split text into chunks based on heading structure.
        
        Args:
            text: Text to split
            chunk_size: Target chunk size
            max_chunk_size: Maximum allowed chunk size (will split if exceeded)
            min_chunk_size: Minimum chunk size (merge small sections)
            include_heading_in_chunk: Whether to include heading text in chunk
            **kwargs: Additional parameters
            
        Returns:
            List of text chunks, each representing a section
        """
        # Allow tenant config overrides
        if 'max_chunk_size' in kwargs:
            chunk_size = kwargs['max_chunk_size']
            max_chunk_size = kwargs['max_chunk_size']
        if 'min_chunk_size' in kwargs:
            min_chunk_size = kwargs['min_chunk_size']
        
        try:
            if not text:
                return []
            
            logger.info(f"HeadingAwareChunker: chunk_size={chunk_size}, max={max_chunk_size}")
            
            # Parse document into sections
            sections = self._parse_sections(text)
            logger.info(f"Parsed {len(sections)} sections from document")
            
            # Build chunks from sections
            chunks = self._build_chunks(
                sections, 
                chunk_size, 
                max_chunk_size, 
                min_chunk_size,
                include_heading_in_chunk
            )
            
            # Clean chunks
            cleaned_chunks = []
            for chunk in chunks:
                cleaned = self.clean_chunk(chunk)
                if cleaned and len(cleaned) >= min_chunk_size:
                    cleaned_chunks.append(cleaned)
            
            logger.info(f"HeadingAwareChunker created {len(cleaned_chunks)} chunks")
            return cleaned_chunks
            
        except Exception as e:
            logger.error(f"Error in heading-aware chunking: {str(e)}", exc_info=True)
            raise
    
    def _detect_heading(self, line: str) -> Optional[Tuple[int, str, str]]:
        """
        Detect if a line is a heading.
        
        Returns: (level, identifier, title) or None if not a heading
        """
        line = line.strip()
        if not line:
            return None
        
        for pattern, level in self.heading_patterns:
            match = re.match(pattern, line, re.MULTILINE)
            if match:
                groups = match.groups()
                if len(groups) == 1:
                    return (level, '', groups[0])
                elif len(groups) >= 2:
                    return (level, groups[0], groups[1])
        
        return None
    
    def _parse_sections(self, text: str) -> List[Dict[str, Any]]:
        """
        Parse text into hierarchical sections.
        
        Returns list of section dicts with:
        - level: Heading level (1=top, 4=deep)
        - heading: Full heading text
        - content: Section content (excluding heading)
        - path: Hierarchical path (e.g., "1. Introduction > 1.1 Purpose")
        """
        lines = text.split('\n')
        sections = []
        
        current_section = None
        current_content = []
        heading_stack = []  # Track heading hierarchy
        
        for line in lines:
            heading_info = self._detect_heading(line)
            
            if heading_info:
                level, identifier, title = heading_info
                
                # Save previous section
                if current_section is not None:
                    current_section['content'] = '\n'.join(current_content).strip()
                    if current_section['content'] or current_section['heading']:
                        sections.append(current_section)
                
                # Update heading stack for hierarchy path
                # Pop headings at same or deeper level
                while heading_stack and heading_stack[-1][0] >= level:
                    heading_stack.pop()
                heading_stack.append((level, line.strip()))
                
                # Build hierarchical path
                path = ' > '.join(h[1] for h in heading_stack)
                
                # Start new section
                current_section = {
                    'level': level,
                    'heading': line.strip(),
                    'identifier': identifier,
                    'title': title,
                    'path': path,
                    'content': ''
                }
                current_content = []
            else:
                current_content.append(line)
        
        # Don't forget the last section
        if current_section is not None:
            current_section['content'] = '\n'.join(current_content).strip()
            if current_section['content'] or current_section['heading']:
                sections.append(current_section)
        elif current_content:
            # No headings found at all - treat as single section
            sections.append({
                'level': 0,
                'heading': '',
                'identifier': '',
                'title': '',
                'path': '',
                'content': '\n'.join(current_content).strip()
            })
        
        return sections
    
    def _build_chunks(
        self, 
        sections: List[Dict[str, Any]],
        target_size: int,
        max_size: int,
        min_size: int,
        include_heading: bool
    ) -> List[str]:
        """
        Build chunks from sections, respecting size constraints.
        """
        chunks = []
        current_chunk = ''
        current_heading_context = ''
        
        for section in sections:
            heading = section['heading']
            content = section['content']
            
            # Build section text
            if include_heading and heading:
                section_text = f"{heading}\n\n{content}" if content else heading
            else:
                section_text = content
            
            # Update heading context for large sections that need splitting
            if heading:
                current_heading_context = heading
            
            # If section fits in current chunk
            if len(current_chunk) + len(section_text) + 2 <= target_size:
                current_chunk = f"{current_chunk}\n\n{section_text}" if current_chunk else section_text
            
            # If section is too large, need to split it
            elif len(section_text) > max_size:
                # First, save current chunk if any
                if current_chunk and len(current_chunk) >= min_size:
                    chunks.append(current_chunk)
                    current_chunk = ''
                
                # Split large section
                split_chunks = self._split_large_section(
                    section_text, 
                    target_size, 
                    max_size,
                    current_heading_context
                )
                chunks.extend(split_chunks[:-1])  # All but last
                current_chunk = split_chunks[-1] if split_chunks else ''
            
            # Current chunk is full, start new one
            else:
                if current_chunk and len(current_chunk) >= min_size:
                    chunks.append(current_chunk)
                current_chunk = section_text
        
        # Don't forget the last chunk
        if current_chunk and len(current_chunk) >= min_size:
            chunks.append(current_chunk)
        
        return chunks
    
    def _split_large_section(
        self, 
        text: str, 
        target_size: int, 
        max_size: int,
        heading_context: str = ''
    ) -> List[str]:
        """
        Split a large section into smaller chunks.
        Tries to split at paragraph, then sentence boundaries.
        """
        chunks = []
        
        # Try splitting by paragraphs first
        paragraphs = text.split('\n\n')
        current_chunk = ''
        
        for para in paragraphs:
            # If paragraph itself is too large, split by sentences
            if len(para) > max_size:
                if current_chunk:
                    chunks.append(current_chunk)
                    current_chunk = ''
                
                # Split by sentences
                sentences = re.split(r'(?<=[.!?])\s+', para)
                for sent in sentences:
                    if len(current_chunk) + len(sent) + 1 <= target_size:
                        current_chunk = f"{current_chunk} {sent}" if current_chunk else sent
                    else:
                        if current_chunk:
                            # Add context marker
                            if heading_context and not current_chunk.startswith(heading_context):
                                current_chunk = f"[{heading_context}]\n{current_chunk}"
                            chunks.append(current_chunk)
                        current_chunk = sent
            
            # Normal paragraph handling
            elif len(current_chunk) + len(para) + 2 <= target_size:
                current_chunk = f"{current_chunk}\n\n{para}" if current_chunk else para
            else:
                if current_chunk:
                    chunks.append(current_chunk)
                current_chunk = para
        
        if current_chunk:
            chunks.append(current_chunk)
        
        return chunks if chunks else [text[:max_size]]
