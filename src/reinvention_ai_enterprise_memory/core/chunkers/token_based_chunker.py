"""
Token-Based Chunker
===================
Chunks text based on actual token count rather than character count.

This is important because:
1. LLM context windows are measured in tokens, not characters
2. Token count varies by language and content (code vs prose)
3. Ensures chunks fit within model limits precisely

Uses tiktoken (OpenAI's tokenizer) which is compatible with most models.
Falls back to approximation if tiktoken unavailable.
"""

from typing import List
import logging
import re

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)

# Try to import tiktoken, fall back to approximation
try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
except ImportError:
    TIKTOKEN_AVAILABLE = False
    logger.warning("tiktoken not available, using character-based approximation (1 token ≈ 4 chars)")


class TokenBasedChunker(BaseChunker):
    """
    Chunks text based on token count using tiktoken.
    
    Ensures chunks fit within LLM context windows precisely.
    Supports configurable tokenizer for different models.
    """
    
    def __init__(self, encoding_name: str = "cl100k_base"):
        """
        Initialize the token-based chunker.
        
        Args:
            encoding_name: Tokenizer encoding to use.
        """
        super().__init__()
        self.encoding_name = encoding_name
        self._encoder = None
        
        if TIKTOKEN_AVAILABLE:
            try:
                self._encoder = tiktoken.get_encoding(encoding_name)
                logger.info(f"TokenBasedChunker initialized with {encoding_name} encoding")
            except Exception as e:
                logger.warning(f"Failed to load tiktoken encoding: {e}")
    
    def _count_tokens(self, text: str) -> int:
        """Count tokens in text."""
        if self._encoder:
            return len(self._encoder.encode(text))
        else:
            # Approximation: ~4 characters per token for English
            return len(text) // 4
    
    def _tokens_to_chars(self, tokens: int) -> int:
        """Approximate character count from tokens."""
        return tokens * 4
    
    def chunk_text(
        self, 
        text: str, 
        chunk_size: int = 512,        # In tokens!
        chunk_overlap: int = 50,       # In tokens!
        min_chunk_size: int = 50,      # In tokens!
        **kwargs
    ) -> List[str]:
        """
        Split text into chunks based on token count.
        
        Args:
            text: Text to split
            chunk_size: Maximum tokens per chunk (default: 512)
            chunk_overlap: Token overlap between chunks (default: 50)
            min_chunk_size: Minimum tokens per chunk (default: 50)
            **kwargs: Additional parameters (supports max_chunk_size, chunk_overlap, min_chunk_size)
            
        Returns:
            List of text chunks, each within token limit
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
            
            total_tokens = self._count_tokens(text)
            logger.info(f"TokenBasedChunker: {total_tokens} total tokens, chunk_size={chunk_size}, overlap={chunk_overlap}")
            
            # If text fits in one chunk, return as-is
            if total_tokens <= chunk_size:
                cleaned = self.clean_chunk(text)
                if cleaned and self._count_tokens(cleaned) >= min_chunk_size:
                    return [cleaned]
                return []
            
            # Split into sentences for better boundaries
            sentences = self._split_into_sentences(text)
            
            chunks = []
            current_chunk_sentences = []
            current_token_count = 0
            
            for sentence in sentences:
                sentence_tokens = self._count_tokens(sentence)
                
                # If single sentence exceeds chunk size, split it
                if sentence_tokens > chunk_size:
                    # Flush current chunk
                    if current_chunk_sentences:
                        chunk_text = ' '.join(current_chunk_sentences)
                        cleaned = self.clean_chunk(chunk_text)
                        if cleaned and self._count_tokens(cleaned) >= min_chunk_size:
                            chunks.append(cleaned)
                        current_chunk_sentences = []
                        current_token_count = 0
                    
                    # Split long sentence
                    sub_chunks = self._split_long_text(sentence, chunk_size, chunk_overlap)
                    chunks.extend(sub_chunks)
                    continue
                
                # If adding this sentence would exceed limit
                if current_token_count + sentence_tokens > chunk_size:
                    # Save current chunk
                    if current_chunk_sentences:
                        chunk_text = ' '.join(current_chunk_sentences)
                        cleaned = self.clean_chunk(chunk_text)
                        if cleaned and self._count_tokens(cleaned) >= min_chunk_size:
                            chunks.append(cleaned)
                        
                        # Calculate overlap sentences
                        if chunk_overlap > 0:
                            overlap_sentences = []
                            overlap_tokens = 0
                            for s in reversed(current_chunk_sentences):
                                s_tokens = self._count_tokens(s)
                                if overlap_tokens + s_tokens <= chunk_overlap:
                                    overlap_sentences.insert(0, s)
                                    overlap_tokens += s_tokens
                                else:
                                    break
                            current_chunk_sentences = overlap_sentences
                            current_token_count = overlap_tokens
                        else:
                            current_chunk_sentences = []
                            current_token_count = 0
                
                # Add sentence to current chunk
                current_chunk_sentences.append(sentence)
                current_token_count += sentence_tokens
            
            # Don't forget the last chunk
            if current_chunk_sentences:
                chunk_text = ' '.join(current_chunk_sentences)
                cleaned = self.clean_chunk(chunk_text)
                if cleaned and self._count_tokens(cleaned) >= min_chunk_size:
                    chunks.append(cleaned)
            
            logger.info(f"TokenBasedChunker created {len(chunks)} chunks")
            return chunks
            
        except Exception as e:
            logger.error(f"Error in token-based chunking: {str(e)}", exc_info=True)
            raise
    
    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences."""
        # Handle common sentence endings while preserving abbreviations
        # Simple approach: split on sentence-ending punctuation followed by space
        sentence_pattern = re.compile(r'(?<=[.!?])\s+(?=[A-Z])')
        sentences = sentence_pattern.split(text)
        
        # Filter empty sentences
        return [s.strip() for s in sentences if s.strip()]
    
    def _split_long_text(
        self, 
        text: str, 
        max_tokens: int, 
        overlap_tokens: int
    ) -> List[str]:
        """
        Split text that's too long even for a single chunk.
        Uses word boundaries.
        """
        words = text.split()
        chunks = []
        current_words = []
        current_tokens = 0
        
        for word in words:
            word_tokens = self._count_tokens(word + ' ')
            
            if current_tokens + word_tokens > max_tokens:
                if current_words:
                    chunk = ' '.join(current_words)
                    cleaned = self.clean_chunk(chunk)
                    if cleaned:
                        chunks.append(cleaned)
                    
                    # Overlap
                    if overlap_tokens > 0:
                        overlap_words = []
                        overlap_count = 0
                        for w in reversed(current_words):
                            w_tokens = self._count_tokens(w + ' ')
                            if overlap_count + w_tokens <= overlap_tokens:
                                overlap_words.insert(0, w)
                                overlap_count += w_tokens
                            else:
                                break
                        current_words = overlap_words
                        current_tokens = overlap_count
                    else:
                        current_words = []
                        current_tokens = 0
            
            current_words.append(word)
            current_tokens += word_tokens
        
        # Last chunk
        if current_words:
            chunk = ' '.join(current_words)
            cleaned = self.clean_chunk(chunk)
            if cleaned:
                chunks.append(cleaned)
        
        return chunks
