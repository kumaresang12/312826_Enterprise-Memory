"""
Chunking Strategies Module

This module provides multiple text chunking strategies for document processing:
1. FixedSizeChunker - Fixed token/character size with overlap
2. RecursiveChunker - Recursive splitting with multiple separators
3. SemanticChunker - Sentence-based semantic chunking
4. ParagraphChunker - Paragraph-based chunking
5. SlidingWindowChunker - Sliding window approach
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import re


@dataclass
class Chunk:
    """Represents a text chunk with metadata."""
    text: str
    start_index: int
    end_index: int
    chunk_type: str  # 'text', 'table', 'code'
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}


class BaseChunker(ABC):
    """Abstract base class for all chunking strategies."""
    
    def __init__(self, chunk_size: int = 512, overlap: int = 50):
        self.chunk_size = chunk_size
        self.overlap = overlap
    
    @abstractmethod
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text into chunks."""
        pass
    
    def _estimate_tokens(self, text: str) -> int:
        """Estimate token count (roughly 4 characters per token)."""
        return len(text) // 4
    
    def _get_word_count(self, text: str) -> int:
        """Get word count of text."""
        return len(text.split())


class FixedSizeChunker(BaseChunker):
    """
    Fixed size chunking with character/token limit and overlap.
    
    Best for: Uniform chunk sizes, simple documents without complex structure.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50,
        use_tokens: bool = True
    ):
        super().__init__(chunk_size, overlap)
        self.use_tokens = use_tokens
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text into fixed-size chunks."""
        if not text.strip():
            return []
        
        chunks = []
        
        if self.use_tokens:
            # Approximate token-based chunking
            words = text.split()
            chars_per_chunk = self.chunk_size * 4  # ~4 chars per token
            overlap_chars = self.overlap * 4
        else:
            chars_per_chunk = self.chunk_size
            overlap_chars = self.overlap
        
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = min(start + chars_per_chunk, text_len)
            
            # Try to break at word boundary
            if end < text_len:
                # Look for last space within the chunk
                last_space = text.rfind(' ', start, end)
                if last_space > start:
                    end = last_space
            
            chunk_text = text[start:end].strip()
            
            if chunk_text:
                chunks.append(Chunk(
                    text=chunk_text,
                    start_index=start,
                    end_index=end,
                    chunk_type=chunk_type,
                    metadata={
                        "strategy": "fixed_size",
                        "chunk_size": self.chunk_size,
                        "overlap": self.overlap
                    }
                ))
            
            # Move start position with overlap
            start = end - overlap_chars
            if start <= chunks[-1].start_index if chunks else 0:
                start = end  # Prevent infinite loop
        
        print(f"[FixedSizeChunker] Created {len(chunks)} chunks")
        return chunks


class RecursiveChunker(BaseChunker):
    """
    Recursive text splitter that tries multiple separators.
    
    Best for: Documents with hierarchical structure, mixed content.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50,
        separators: Optional[List[str]] = None
    ):
        super().__init__(chunk_size, overlap)
        self.separators = separators or ["\n\n\n", "\n\n", "\n", ". ", " ", ""]
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Recursively split text using multiple separators."""
        if not text.strip():
            return []
        
        chunks = []
        self._recursive_split(text, 0, 0, chunks, chunk_type)
        
        # Apply overlap
        chunks = self._apply_overlap(chunks, text)
        
        print(f"[RecursiveChunker] Created {len(chunks)} chunks")
        return chunks
    
    def _recursive_split(
        self, 
        text: str, 
        sep_idx: int, 
        base_index: int,
        chunks: List[Chunk],
        chunk_type: str
    ):
        """Recursively split text."""
        if sep_idx >= len(self.separators):
            # Base case: can't split further
            if text.strip():
                chunks.append(Chunk(
                    text=text.strip(),
                    start_index=base_index,
                    end_index=base_index + len(text),
                    chunk_type=chunk_type,
                    metadata={"strategy": "recursive"}
                ))
            return
        
        sep = self.separators[sep_idx]
        
        if not sep:
            # Empty separator - split by characters
            parts = list(text)
        else:
            parts = text.split(sep)
        
        current_chunk = []
        current_len = 0
        current_start = base_index
        
        for i, part in enumerate(parts):
            part_with_sep = part + (sep if i < len(parts) - 1 and sep else "")
            part_len = self._estimate_tokens(part_with_sep)
            
            if part_len > self.chunk_size:
                # Part is too large, split further
                if current_chunk:
                    chunk_text = sep.join(current_chunk) if sep else "".join(current_chunk)
                    if chunk_text.strip():
                        chunks.append(Chunk(
                            text=chunk_text.strip(),
                            start_index=current_start,
                            end_index=current_start + len(chunk_text),
                            chunk_type=chunk_type,
                            metadata={"strategy": "recursive"}
                        ))
                    current_chunk = []
                    current_len = 0
                
                self._recursive_split(
                    part_with_sep, 
                    sep_idx + 1, 
                    base_index,
                    chunks,
                    chunk_type
                )
            elif current_len + part_len > self.chunk_size:
                # Would exceed limit, flush current chunk
                chunk_text = sep.join(current_chunk) if sep else "".join(current_chunk)
                if chunk_text.strip():
                    chunks.append(Chunk(
                        text=chunk_text.strip(),
                        start_index=current_start,
                        end_index=current_start + len(chunk_text),
                        chunk_type=chunk_type,
                        metadata={"strategy": "recursive"}
                    ))
                current_chunk = [part]
                current_len = part_len
                current_start = base_index
            else:
                current_chunk.append(part)
                current_len += part_len
        
        # Flush remaining
        if current_chunk:
            chunk_text = sep.join(current_chunk) if sep else "".join(current_chunk)
            if chunk_text.strip():
                chunks.append(Chunk(
                    text=chunk_text.strip(),
                    start_index=current_start,
                    end_index=current_start + len(chunk_text),
                    chunk_type=chunk_type,
                    metadata={"strategy": "recursive"}
                ))
    
    def _apply_overlap(self, chunks: List[Chunk], original_text: str) -> List[Chunk]:
        """Apply overlap between consecutive chunks."""
        if len(chunks) <= 1 or self.overlap <= 0:
            return chunks
        
        overlapped_chunks = []
        
        for i, chunk in enumerate(chunks):
            if i == 0:
                overlapped_chunks.append(chunk)
                continue
            
            prev_chunk = chunks[i - 1]
            overlap_text = prev_chunk.text[-self.overlap * 4:] if len(prev_chunk.text) > self.overlap * 4 else ""
            
            new_text = overlap_text + " " + chunk.text if overlap_text else chunk.text
            overlapped_chunks.append(Chunk(
                text=new_text.strip(),
                start_index=chunk.start_index,
                end_index=chunk.end_index,
                chunk_type=chunk.chunk_type,
                metadata=chunk.metadata
            ))
        
        return overlapped_chunks


class SemanticChunker(BaseChunker):
    """
    Semantic chunking based on sentence boundaries.
    
    Best for: Preserving semantic meaning, natural language documents.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50,
        min_sentences: int = 1
    ):
        super().__init__(chunk_size, overlap)
        self.min_sentences = min_sentences
        self._sentence_pattern = re.compile(
            r'(?<=[.!?])\s+(?=[A-Z])|(?<=[.!?])\s*$'
        )
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text into semantic chunks based on sentences."""
        if not text.strip():
            return []
        
        # Split into sentences
        sentences = self._split_sentences(text)
        
        chunks = []
        current_sentences = []
        current_len = 0
        start_index = 0
        
        for sentence in sentences:
            sentence_len = self._estimate_tokens(sentence)
            
            if current_len + sentence_len > self.chunk_size and len(current_sentences) >= self.min_sentences:
                # Flush current chunk
                chunk_text = " ".join(current_sentences)
                chunks.append(Chunk(
                    text=chunk_text.strip(),
                    start_index=start_index,
                    end_index=start_index + len(chunk_text),
                    chunk_type=chunk_type,
                    metadata={
                        "strategy": "semantic",
                        "sentence_count": len(current_sentences)
                    }
                ))
                
                # Keep overlap sentences
                overlap_count = max(1, self.overlap // 50)  # Approx sentences for overlap
                current_sentences = current_sentences[-overlap_count:] if overlap_count < len(current_sentences) else []
                current_len = sum(self._estimate_tokens(s) for s in current_sentences)
                start_index += len(chunk_text) - len(" ".join(current_sentences))
            
            current_sentences.append(sentence)
            current_len += sentence_len
        
        # Flush remaining
        if current_sentences:
            chunk_text = " ".join(current_sentences)
            chunks.append(Chunk(
                text=chunk_text.strip(),
                start_index=start_index,
                end_index=start_index + len(chunk_text),
                chunk_type=chunk_type,
                metadata={
                    "strategy": "semantic",
                    "sentence_count": len(current_sentences)
                }
            ))
        
        print(f"[SemanticChunker] Created {len(chunks)} chunks")
        return chunks
    
    def _split_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Simple sentence splitting
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip()]


class ParagraphChunker(BaseChunker):
    """
    Paragraph-based chunking.
    
    Best for: Well-structured documents with clear paragraph breaks.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50,
        merge_small: bool = True
    ):
        super().__init__(chunk_size, overlap)
        self.merge_small = merge_small
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text into paragraph-based chunks."""
        if not text.strip():
            return []
        
        # Split by paragraph markers
        paragraphs = re.split(r'\n\s*\n', text)
        paragraphs = [p.strip() for p in paragraphs if p.strip()]
        
        chunks = []
        current_paragraphs = []
        current_len = 0
        start_index = 0
        
        for para in paragraphs:
            para_len = self._estimate_tokens(para)
            
            if para_len > self.chunk_size:
                # Paragraph too large, split it
                if current_paragraphs:
                    chunk_text = "\n\n".join(current_paragraphs)
                    chunks.append(Chunk(
                        text=chunk_text,
                        start_index=start_index,
                        end_index=start_index + len(chunk_text),
                        chunk_type=chunk_type,
                        metadata={"strategy": "paragraph"}
                    ))
                    current_paragraphs = []
                    current_len = 0
                
                # Use recursive chunker for large paragraphs
                sub_chunker = RecursiveChunker(self.chunk_size, self.overlap)
                sub_chunks = sub_chunker.chunk(para, chunk_type)
                chunks.extend(sub_chunks)
                
            elif current_len + para_len > self.chunk_size:
                # Flush current
                chunk_text = "\n\n".join(current_paragraphs)
                chunks.append(Chunk(
                    text=chunk_text,
                    start_index=start_index,
                    end_index=start_index + len(chunk_text),
                    chunk_type=chunk_type,
                    metadata={"strategy": "paragraph"}
                ))
                
                current_paragraphs = [para]
                current_len = para_len
                start_index += len(chunk_text)
            else:
                current_paragraphs.append(para)
                current_len += para_len
        
        # Flush remaining
        if current_paragraphs:
            chunk_text = "\n\n".join(current_paragraphs)
            chunks.append(Chunk(
                text=chunk_text,
                start_index=start_index,
                end_index=start_index + len(chunk_text),
                chunk_type=chunk_type,
                metadata={"strategy": "paragraph"}
            ))
        
        print(f"[ParagraphChunker] Created {len(chunks)} chunks")
        return chunks


class SlidingWindowChunker(BaseChunker):
    """
    Sliding window chunking with configurable step size.
    
    Best for: Maximum context preservation, search applications.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50,
        step_size: Optional[int] = None
    ):
        super().__init__(chunk_size, overlap)
        self.step_size = step_size or (chunk_size - overlap)
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text using sliding window approach."""
        if not text.strip():
            return []
        
        words = text.split()
        chunks = []
        
        # Convert to word-based window
        words_per_chunk = self.chunk_size  # Approximate words = tokens for simplicity
        step_words = self.step_size
        
        i = 0
        while i < len(words):
            end = min(i + words_per_chunk, len(words))
            chunk_words = words[i:end]
            chunk_text = " ".join(chunk_words)
            
            chunks.append(Chunk(
                text=chunk_text,
                start_index=i,
                end_index=end,
                chunk_type=chunk_type,
                metadata={
                    "strategy": "sliding_window",
                    "step_size": step_words,
                    "word_start": i,
                    "word_end": end
                }
            ))
            
            i += step_words
            if i >= len(words):
                break
        
        print(f"[SlidingWindowChunker] Created {len(chunks)} chunks")
        return chunks


class CodeAwareChunker(BaseChunker):
    """
    Code-aware chunking that preserves code blocks.
    
    Best for: Technical documents with code snippets.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512, 
        overlap: int = 50
    ):
        super().__init__(chunk_size, overlap)
        self._code_pattern = re.compile(
            r'```[\s\S]*?```|`[^`]+`',
            re.MULTILINE
        )
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text while preserving code blocks."""
        if not text.strip():
            return []
        
        chunks = []
        
        # Find all code blocks
        code_blocks = list(self._code_pattern.finditer(text))
        
        if not code_blocks:
            # No code, use recursive chunker
            sub_chunker = RecursiveChunker(self.chunk_size, self.overlap)
            return sub_chunker.chunk(text, chunk_type)
        
        last_end = 0
        sub_chunker = RecursiveChunker(self.chunk_size, self.overlap)
        
        for match in code_blocks:
            # Chunk text before code block
            if match.start() > last_end:
                pre_text = text[last_end:match.start()]
                pre_chunks = sub_chunker.chunk(pre_text, "text")
                chunks.extend(pre_chunks)
            
            # Add code block as single chunk (or split if too large)
            code_text = match.group()
            code_len = self._estimate_tokens(code_text)
            
            if code_len <= self.chunk_size:
                chunks.append(Chunk(
                    text=code_text,
                    start_index=match.start(),
                    end_index=match.end(),
                    chunk_type="code",
                    metadata={"strategy": "code_aware", "is_code_block": True}
                ))
            else:
                # Split large code blocks by lines
                code_lines = code_text.split('\n')
                current_lines = []
                current_len = 0
                
                for line in code_lines:
                    line_len = self._estimate_tokens(line)
                    if current_len + line_len > self.chunk_size and current_lines:
                        chunks.append(Chunk(
                            text='\n'.join(current_lines),
                            start_index=match.start(),
                            end_index=match.end(),
                            chunk_type="code",
                            metadata={"strategy": "code_aware", "is_code_block": True}
                        ))
                        current_lines = []
                        current_len = 0
                    current_lines.append(line)
                    current_len += line_len
                
                if current_lines:
                    chunks.append(Chunk(
                        text='\n'.join(current_lines),
                        start_index=match.start(),
                        end_index=match.end(),
                        chunk_type="code",
                        metadata={"strategy": "code_aware", "is_code_block": True}
                    ))
            
            last_end = match.end()
        
        # Chunk remaining text
        if last_end < len(text):
            remaining_text = text[last_end:]
            remaining_chunks = sub_chunker.chunk(remaining_text, "text")
            chunks.extend(remaining_chunks)
        
        print(f"[CodeAwareChunker] Created {len(chunks)} chunks")
        return chunks


class MarkdownHeaderChunker(BaseChunker):
    """
    Chunks text by markdown headers (# ## ### etc.) or numbered sections.
    
    Best for: RFPs, technical docs, structured documents with clear sections.
    Preserves document hierarchy and section context.
    """
    
    # Patterns for section headers
    HEADER_PATTERNS = [
        r'^#{1,6}\s+.+$',  # Markdown headers: # Title, ## Section
        r'^\d+\.\s+.+$',   # Numbered: 1. Section, 2. Section
        r'^\d+\.\d+\s+.+$',  # Sub-numbered: 1.1 Subsection
        r'^[A-Z][A-Z\s]+:?\s*$',  # ALL CAPS HEADERS
        r'^Section\s+\d+',  # Section 1, Section 2
        r'^Article\s+\d+',  # Article 1 (contracts)
        r'^Exhibit\s+[A-Z]',  # Exhibit A (RFPs)
    ]
    
    def __init__(self, chunk_size: int = 512, overlap: int = 50):
        super().__init__(chunk_size, overlap)
        self._header_pattern = re.compile(
            '|'.join(self.HEADER_PATTERNS),
            re.MULTILINE
        )
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Split text by headers/sections."""
        if not text.strip():
            return []
        
        chunks = []
        lines = text.split('\n')
        
        current_section = []
        current_header = "Introduction"
        section_start = 0
        
        for i, line in enumerate(lines):
            # Check if line is a header
            if self._header_pattern.match(line.strip()):
                # Save previous section if it has content
                if current_section:
                    section_text = '\n'.join(current_section).strip()
                    if section_text:
                        # If section is too large, sub-chunk it
                        section_chunks = self._chunk_section(
                            section_text, 
                            current_header,
                            section_start,
                            chunk_type
                        )
                        chunks.extend(section_chunks)
                
                # Start new section
                current_header = line.strip()
                current_section = [line]
                section_start = i
            else:
                current_section.append(line)
        
        # Don't forget last section
        if current_section:
            section_text = '\n'.join(current_section).strip()
            if section_text:
                section_chunks = self._chunk_section(
                    section_text,
                    current_header,
                    section_start,
                    chunk_type
                )
                chunks.extend(section_chunks)
        
        print(f"[MarkdownHeaderChunker] Created {len(chunks)} chunks")
        return chunks
    
    def _chunk_section(
        self, 
        text: str, 
        header: str, 
        start_idx: int,
        chunk_type: str
    ) -> List[Chunk]:
        """Chunk a section, splitting if too large."""
        tokens = self._estimate_tokens(text)
        
        if tokens <= self.chunk_size:
            return [Chunk(
                text=text,
                start_index=start_idx,
                end_index=start_idx + len(text),
                chunk_type=chunk_type,
                metadata={"strategy": "markdown_header", "section": header}
            )]
        
        # Section too large - use recursive chunking
        sub_chunker = RecursiveChunker(self.chunk_size, self.overlap)
        sub_chunks = sub_chunker.chunk(text, chunk_type)
        
        # Add section header to metadata
        for chunk in sub_chunks:
            chunk.metadata["section"] = header
            chunk.metadata["strategy"] = "markdown_header"
        
        return sub_chunks


class ParentChildChunker(BaseChunker):
    """
    Creates small child chunks for precise search + links to larger parent chunks.
    
    Best for: RFPs, contracts, Q&A systems where you need:
    - HIGH PRECISION search (small chunks match better)
    - FULL CONTEXT for answers (parent has surrounding text)
    
    Returns both parent and child chunks. Child chunks have parent_id in metadata.
    """
    
    def __init__(
        self, 
        chunk_size: int = 512,  # Parent chunk size
        overlap: int = 50,
        child_chunk_size: int = 100,  # Child chunk size (smaller = more precise)
        child_overlap: int = 20
    ):
        super().__init__(chunk_size, overlap)
        self.child_chunk_size = child_chunk_size
        self.child_overlap = child_overlap
    
    def chunk(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Create parent chunks, then split each into smaller child chunks."""
        if not text.strip():
            return []
        
        # First, create parent chunks
        parent_chunker = RecursiveChunker(self.chunk_size, self.overlap)
        parent_chunks = parent_chunker.chunk(text, chunk_type)
        
        all_chunks = []
        
        for parent_idx, parent in enumerate(parent_chunks):
            parent_id = f"parent_{parent_idx}"
            
            # Add parent chunk with ID
            parent.metadata["chunk_role"] = "parent"
            parent.metadata["parent_id"] = parent_id
            parent.metadata["strategy"] = "parent_child"
            all_chunks.append(parent)
            
            # Create child chunks from parent
            child_chunker = FixedSizeChunker(self.child_chunk_size, self.child_overlap)
            child_chunks = child_chunker.chunk(parent.text, chunk_type)
            
            for child_idx, child in enumerate(child_chunks):
                child.metadata["chunk_role"] = "child"
                child.metadata["parent_id"] = parent_id
                child.metadata["child_idx"] = child_idx
                child.metadata["strategy"] = "parent_child"
                # Store parent text for context retrieval
                child.metadata["parent_text"] = parent.text
                all_chunks.append(child)
        
        parent_count = len(parent_chunks)
        child_count = len(all_chunks) - parent_count
        print(f"[ParentChildChunker] Created {len(all_chunks)} chunks ({parent_count} parents, {child_count} children)")
        return all_chunks
    
    def get_children_only(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Get only child chunks (for embedding/search)."""
        all_chunks = self.chunk(text, chunk_type)
        return [c for c in all_chunks if c.metadata.get("chunk_role") == "child"]
    
    def get_parents_only(self, text: str, chunk_type: str = "text") -> List[Chunk]:
        """Get only parent chunks (for context)."""
        all_chunks = self.chunk(text, chunk_type)
        return [c for c in all_chunks if c.metadata.get("chunk_role") == "parent"]


# Factory function
def get_chunker(
    strategy: str = "recursive",
    chunk_size: int = 512,
    overlap: int = 50,
    **kwargs
) -> BaseChunker:
    """
    Factory function to get a chunker by strategy name.
    
    Args:
        strategy: One of 'fixed', 'recursive', 'semantic', 'paragraph', 
                  'sliding_window', 'code_aware', 'markdown_header', 'parent_child'
        chunk_size: Maximum tokens per chunk
        overlap: Token overlap between chunks
        **kwargs: Additional strategy-specific parameters
    
    Returns:
        A chunker instance
    """
    chunkers = {
        "fixed": FixedSizeChunker,
        "recursive": RecursiveChunker,
        "semantic": SemanticChunker,
        "paragraph": ParagraphChunker,
        "sliding_window": SlidingWindowChunker,
        "code_aware": CodeAwareChunker,
        "markdown_header": MarkdownHeaderChunker,
        "parent_child": ParentChildChunker
    }
    
    if strategy not in chunkers:
        raise ValueError(f"Unknown strategy: {strategy}. Available: {list(chunkers.keys())}")
    
    return chunkers[strategy](chunk_size=chunk_size, overlap=overlap, **kwargs)


# Utility to compare chunking results
def compare_chunking_strategies(
    text: str,
    strategies: List[str] = None,
    chunk_size: int = 512,
    overlap: int = 50
) -> Dict[str, List[Chunk]]:
    """
    Compare different chunking strategies on the same text.
    
    Args:
        text: Input text to chunk
        strategies: List of strategy names to compare
        chunk_size: Maximum tokens per chunk
        overlap: Token overlap
    
    Returns:
        Dictionary mapping strategy names to their chunks
    """
    if strategies is None:
        strategies = ["fixed", "recursive", "semantic", "paragraph", "sliding_window"]
    
    results = {}
    
    for strategy in strategies:
        chunker = get_chunker(strategy, chunk_size, overlap)
        chunks = chunker.chunk(text)
        results[strategy] = chunks
        
        print(f"\n{'='*60}")
        print(f"Strategy: {strategy}")
        print(f"Number of chunks: {len(chunks)}")
        print(f"Average chunk size: {sum(len(c.text) for c in chunks) / len(chunks):.0f} chars")
        print(f"{'='*60}")
    
    return results
