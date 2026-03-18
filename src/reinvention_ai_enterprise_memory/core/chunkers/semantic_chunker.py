"""
Semantic Chunker
Chunks text based on semantic coherence using sentence grouping and similarity heuristics
"""

from typing import List
import logging
import re

# Optional imports with fallbacks
try:
    import nltk
    NLTK_AVAILABLE = True
    # Download NLTK punkt tokenizer if not already downloaded
    # NLTK 3.8+ uses 'punkt_tab' instead of 'punkt'
    try:
        nltk.data.find('tokenizers/punkt_tab')
    except LookupError:
        try:
            nltk.download('punkt_tab', quiet=True)
        except Exception:
            # Fallback to old resource name for compatibility
            try:
                nltk.download('punkt', quiet=True)
            except Exception as e:
                logging.getLogger(__name__).warning(
                    "Failed to download NLTK punkt tokenizer (both punkt_tab and punkt): %s. "
                    "Sentence tokenization may be limited.", str(e)
                )
except ImportError:
    NLTK_AVAILABLE = False

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker

logger = logging.getLogger(__name__)


class SemanticChunker(BaseChunker):
    """Chunk text based on semantic coherence"""

    def chunk_text(
        self,
        text: str,
        max_chunk_size: int = 1000,
        min_chunk_size: int = 200,
        similarity_threshold: float = 0.3,
        sentences_per_chunk: int = 5,
        **kwargs
    ) -> List[str]:
        """
        Split text into semantically coherent chunks

        Args:
            text: Text to split
            max_chunk_size: Maximum characters per chunk
            min_chunk_size: Minimum characters per chunk
            similarity_threshold: Similarity threshold for grouping
            sentences_per_chunk: Target number of sentences per chunk
            **kwargs: Additional parameters

        Returns:
            List of text chunks
        """
        # Allow tenant config overrides
        if 'max_chunk_size' in kwargs:
            max_chunk_size = kwargs['max_chunk_size']
        if 'min_chunk_size' in kwargs:
            min_chunk_size = kwargs['min_chunk_size']
        if 'similarity_threshold' in kwargs:
            similarity_threshold = kwargs['similarity_threshold']
        if 'sentences_per_chunk' in kwargs:
            sentences_per_chunk = kwargs['sentences_per_chunk']
        
        try:
            if not text:
                return []

            # Split text into sentences
            sentences = self._split_into_sentences(text)
            if not sentences:
                return []

            # Group sentences into semantic chunks
            chunks = self._create_semantic_chunks(
                sentences,
                max_chunk_size,
                min_chunk_size,
                similarity_threshold,
                sentences_per_chunk
            )

            # Clean and filter chunks
            cleaned_chunks = []
            for chunk in chunks:
                cleaned = self.clean_chunk(chunk)
                if cleaned and len(cleaned) >= min_chunk_size:
                    cleaned_chunks.append(cleaned)

            logger.info(f"SemanticChunker created {len(cleaned_chunks)} chunks from {len(sentences)} sentences")
            return cleaned_chunks

        except Exception as e:
            logger.error(f"Error in semantic chunking: {str(e)}", exc_info=True)
            raise

    def _split_into_sentences(self, text: str) -> List[str]:
        """Split text into sentences using NLTK or fallback method"""
        if NLTK_AVAILABLE:
            try:
                # Clean the text
                text = re.sub(r'\n+', ' ', text)
                text = re.sub(r'\s+', ' ', text)

                # Use NLTK sentence tokenizer
                sentences = nltk.sent_tokenize(text)

                # Filter out very short sentences (likely artifacts)
                filtered_sentences = []
                for sentence in sentences:
                    sentence = sentence.strip()
                    if len(sentence) > 10:  # Minimum sentence length
                        filtered_sentences.append(sentence)

                return filtered_sentences
            except Exception as e:
                logger.warning(f"Error using NLTK sentence tokenizer: {str(e)}, falling back to simple split")

        # Fallback: split on periods, question marks, exclamation marks
        sentences = re.split(r'(?<=[.!?])\s+', text)
        return [s.strip() for s in sentences if s.strip() and len(s.strip()) > 10]

    def _create_semantic_chunks(
        self,
        sentences: List[str],
        max_chunk_size: int,
        min_chunk_size: int,
        similarity_threshold: float,
        sentences_per_chunk: int
    ) -> List[str]:
        """Create semantic chunks by grouping related sentences"""
        if not sentences:
            return []

        chunks = []
        current_chunk_sentences = []
        current_chunk_text = ""

        for i, sentence in enumerate(sentences):
            # Check if adding this sentence would exceed max chunk size
            potential_text = current_chunk_text + " " + sentence if current_chunk_text else sentence

            if len(potential_text) > max_chunk_size and current_chunk_sentences:
                # Current chunk is full, save it
                if current_chunk_text:
                    chunks.append(current_chunk_text)
                current_chunk_sentences = [sentence]
                current_chunk_text = sentence
            else:
                # Add sentence to current chunk
                current_chunk_sentences.append(sentence)
                current_chunk_text = potential_text

                # Check if we should split based on sentence count and semantic coherence
                if (len(current_chunk_sentences) >= sentences_per_chunk and
                    len(current_chunk_text) >= min_chunk_size):

                    # Check semantic coherence - if next sentence is dissimilar, split here
                    if i + 1 < len(sentences):
                        next_sentence = sentences[i + 1]
                        if not self._sentences_are_related(current_chunk_sentences[-1], next_sentence, similarity_threshold):
                            chunks.append(current_chunk_text)
                            current_chunk_sentences = []
                            current_chunk_text = ""
                            continue

                    # If we've reached the target sentence count, consider splitting
                    if len(current_chunk_sentences) >= sentences_per_chunk * 1.5:
                        chunks.append(current_chunk_text)
                        current_chunk_sentences = []
                        current_chunk_text = ""

        # Add remaining sentences as final chunk
        if current_chunk_text:
            chunks.append(current_chunk_text)

        return chunks

    def _sentences_are_related(self, sentence1: str, sentence2: str, threshold: float) -> bool:
        """
        Check if two sentences are semantically related using TF-IDF similarity or fallback
        """
        if SKLEARN_AVAILABLE:
            try:
                if not sentence1 or not sentence2:
                    return False

                # Create TF-IDF vectors for the two sentences
                vectorizer = TfidfVectorizer(stop_words='english', min_df=1)
                tfidf_matrix = vectorizer.fit_transform([sentence1, sentence2])

                # Convert to dense array for cosine similarity calculation
                tfidf_dense = tfidf_matrix.toarray()  # type: ignore

                # Calculate cosine similarity
                similarity_matrix = cosine_similarity(tfidf_dense[0:1], tfidf_dense[1:2])
                similarity = float(similarity_matrix[0, 0])

                return similarity >= threshold
            except Exception as e:
                logger.warning(f"Error calculating similarity: {str(e)}, using fallback")

        # Fallback: simple word overlap check
        if not sentence1 or not sentence2:
            return False

        words1 = set(sentence1.lower().split())
        words2 = set(sentence2.lower().split())

        # Remove common stop words
        stop_words = {'the', 'a', 'an', 'and', 'or', 'but', 'in', 'on', 'at', 'to', 'for', 'of', 'with', 'by', 'is', 'are', 'was', 'were'}
        words1 = words1 - stop_words
        words2 = words2 - stop_words

        if not words1 or not words2:
            return False

        # Calculate Jaccard similarity
        intersection = len(words1 & words2)
        union = len(words1 | words2)

        if union == 0:
            return False

        similarity = intersection / union
        return similarity >= threshold