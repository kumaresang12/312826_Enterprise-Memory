"""
BM25 Ranking Module
Implements Best Matching 25 (BM25) algorithm for text relevance ranking
Used for hybrid search combining vector similarity with lexical relevance
"""

import logging
import math
from typing import List, Dict, Any, Tuple
from collections import defaultdict, Counter
import re

logger = logging.getLogger(__name__)


class BM25Ranker:
    """
    BM25 (Best Matching 25) implementation for relevance ranking
    
    BM25 is a probabilistic information retrieval framework that ranks documents
    based on their relevance to a search query. It's widely used in search engines.
    
    Parameters:
        k1: Controls term frequency saturation point (default: 1.5)
        b: Controls how much effect document length has on relevance (default: 0.75)
        k3: Controls query term frequency saturation (default: 1.5)
    """
    
    def __init__(self, k1: float = 1.5, b: float = 0.75, k3: float = 1.5):
        """
        Initialize BM25 ranker
        
        Args:
            k1: Term frequency saturation parameter (1.2-2.0 typical)
            b: Length normalization parameter (0.0-1.0, where 0=no normalization)
            k3: Query term frequency parameter (0-1000, typical 0-10)
        """
        self.k1 = k1
        self.b = b
        self.k3 = k3
        self.documents = []
        self.corpus_size = 0
        self.avg_doc_length = 0
        self.doc_lengths = {}
        self.word_freqs = defaultdict(lambda: defaultdict(int))
        self.idf = {}
        self.word_set = set()
    
    def add_documents(self, documents: List[Dict[str, str]]) -> None:
        """
        Add documents to the BM25 corpus
        
        Args:
            documents: List of documents with 'id' and 'text' keys
        """
        corpus_length = 0
        
        for doc in documents:
            doc_id = doc.get('id')
            text = doc.get('text', '')
            
            if not doc_id or not text:
                logger.warning(f"Skipping document with missing id or text: {doc}")
                continue
            
            # Tokenize document
            tokens = self._tokenize(text)
            self.documents.append({'id': doc_id, 'text': text})
            self.doc_lengths[doc_id] = len(tokens)
            corpus_length += len(tokens)
            
            # Calculate word frequencies for this document
            for token in tokens:
                self.word_freqs[doc_id][token] += 1
                self.word_set.add(token)
        
        # Calculate average document length and corpus size
        self.corpus_size = len(self.documents)
        self.avg_doc_length = corpus_length / self.corpus_size if self.corpus_size > 0 else 0
        
        # Calculate IDF for all words
        self._calculate_idf()
        
        logger.info(
            f"BM25: Indexed {self.corpus_size} documents, "
            f"avg_length={self.avg_doc_length:.2f}, vocab_size={len(self.word_set)}"
        )
    
    def _tokenize(self, text: str) -> List[str]:
        """
        Tokenize text into lowercase words
        
        Args:
            text: Text to tokenize
            
        Returns:
            List of tokens
        """
        # Convert to lowercase and split by non-alphanumeric characters
        tokens = re.findall(r'\b\w+\b', text.lower())
        return tokens
    
    def _calculate_idf(self) -> None:
        """Calculate Inverse Document Frequency for all words"""
        for word in self.word_set:
            # Count documents containing this word
            doc_count = sum(1 for doc_id in self.word_freqs if word in self.word_freqs[doc_id])
            
            # IDF formula: log((N - n + 0.5) / (n + 0.5))
            # where N is total documents, n is documents containing word
            idf = math.log((self.corpus_size - doc_count + 0.5) / (doc_count + 0.5))
            self.idf[word] = max(idf, 0)  # Ensure non-negative
    
    def rank(self, query: str) -> List[Tuple[str, float]]:
        """
        Rank documents by relevance to query using BM25
        
        Args:
            query: Search query string
            
        Returns:
            List of (document_id, score) tuples sorted by score descending
        """
        if not self.documents or not query:
            return []
        
        # Tokenize query
        query_tokens = self._tokenize(query)
        if not query_tokens:
            return []
        
        # Count query term frequencies
        query_freqs = Counter(query_tokens)
        
        # Calculate BM25 score for each document
        scores = []
        for doc in self.documents:
            doc_id = doc['id']
            score = self._calculate_bm25_score(
                doc_id=doc_id,
                query_freqs=query_freqs,
                doc_length=self.doc_lengths[doc_id]
            )
            if score > 0:
                scores.append((doc_id, score))
        
        # Sort by score descending
        scores.sort(key=lambda x: x[1], reverse=True)
        return scores
    
    def _calculate_bm25_score(
        self,
        doc_id: str,
        query_freqs: Counter,
        doc_length: int
    ) -> float:
        """
        Calculate BM25 score for a single document
        
        BM25 formula:
        score = Σ IDF(qi) * (f(qi,D) * (k1 + 1)) / (f(qi,D) + k1 * (1 - b + b * |D| / avgdl))
        
        where:
            IDF(qi) = inverse document frequency of query term i
            f(qi,D) = frequency of query term i in document D
            |D| = length of document D
            avgdl = average document length
            k1, b = tuning parameters
        """
        score = 0.0
        
        for query_term, query_freq in query_freqs.items():
            if query_term not in self.idf:
                continue
            
            # Term frequency in document
            term_freq = self.word_freqs[doc_id].get(query_term, 0)
            if term_freq == 0:
                continue
            
            # IDF component
            idf = self.idf[query_term]
            
            # BM25 formula numerator
            numerator = term_freq * (self.k1 + 1)
            
            # BM25 formula denominator with length normalization
            denominator = term_freq + self.k1 * (
                1 - self.b + self.b * (doc_length / self.avg_doc_length)
            )
            
            # Query term frequency component (typically small)
            query_component = (query_freq * (self.k3 + 1)) / (query_freq + self.k3)
            
            # Add to total score
            score += idf * (numerator / denominator) * query_component
        
        return score
    
    def get_top_k(self, query: str, k: int = 10) -> List[Dict[str, Any]]:
        """
        Get top-k most relevant documents for a query
        
        Args:
            query: Search query
            k: Number of results to return
            
        Returns:
            List of top-k documents with scores
        """
        ranked = self.rank(query)
        
        results = []
        for doc_id, score in ranked[:k]:
            # Find document details
            doc = next((d for d in self.documents if d['id'] == doc_id), None)
            if doc:
                results.append({
                    'id': doc_id,
                    'text': doc['text'],
                    'bm25_score': score,
                    'normalized_score': self._normalize_score(score, ranked)
                })
        
        return results
    
    def _normalize_score(self, score: float, all_scores: List[Tuple[str, float]]) -> float:
        """
        Normalize BM25 score to 0-1 range
        
        Args:
            score: Raw BM25 score
            all_scores: All scores for normalization context
            
        Returns:
            Normalized score between 0 and 1
        """
        if not all_scores:
            return 0.0
        
        scores = [s[1] for s in all_scores]
        min_score = min(scores)
        max_score = max(scores)
        
        if max_score == min_score:
            return 1.0 if score == max_score else 0.0
        
        return (score - min_score) / (max_score - min_score)
    
    def clear(self) -> None:
        """Clear all indexed documents"""
        self.documents = []
        self.corpus_size = 0
        self.avg_doc_length = 0
        self.doc_lengths = {}
        self.word_freqs = defaultdict(lambda: defaultdict(int))
        self.idf = {}
        self.word_set = set()
        logger.info("BM25 ranker cleared")


class BM25HybridScore:
    """
    Combine BM25 lexical relevance with vector semantic similarity
    for hybrid search results
    """
    
    @staticmethod
    def combine_scores(
        vector_score: float,
        bm25_score: float,
        vector_weight: float = 0.6,
        bm25_weight: float = 0.4,
        normalize: bool = True
    ) -> float:
        """
        Combine vector similarity and BM25 scores
        
        Args:
            vector_score: Cosine similarity score (0-1)
            bm25_score: BM25 relevance score (usually 0-10+, normalized to 0-1)
            vector_weight: Weight for vector similarity
            bm25_weight: Weight for BM25 score
            normalize: Whether to normalize bm25_score to 0-1 range
            
        Returns:
            Combined hybrid score (0-1)
        """
        # Normalize BM25 score if provided
        if normalize and bm25_score > 1.0:
            # Sigmoid normalization for BM25 (handles unbounded scores)
            normalized_bm25 = 1.0 / (1.0 + math.exp(-bm25_score / 5.0))
        else:
            normalized_bm25 = min(bm25_score, 1.0)
        
        # Weighted combination
        if vector_weight + bm25_weight == 0:
            return 0.0
        
        hybrid_score = (
            (vector_score * vector_weight + normalized_bm25 * bm25_weight) /
            (vector_weight + bm25_weight)
        )
        
        return min(hybrid_score, 1.0)  # Ensure <= 1.0
    
    @staticmethod
    def merge_results(
        vector_results: List[Dict[str, Any]],
        bm25_results: List[Dict[str, Any]],
        vector_weight: float = 0.6,
        bm25_weight: float = 0.4,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Merge and re-rank vector search results with BM25 scores
        
        Args:
            vector_results: Results from vector similarity search
            bm25_results: Results from BM25 search
            vector_weight: Weight for vector similarity
            bm25_weight: Weight for BM25 score
            top_k: Number of results to return
            
        Returns:
            Merged and re-ranked results
        """
        # Create score maps
        vector_scores = {r['id']: r.get('score', 0) for r in vector_results}
        bm25_scores = {r['id']: r.get('bm25_score', 0) for r in bm25_results}
        
        # Get all unique document IDs
        all_ids = set(vector_scores.keys()) | set(bm25_scores.keys())
        
        # Calculate hybrid scores
        hybrid_results = []
        for doc_id in all_ids:
            vector_score = vector_scores.get(doc_id, 0)
            bm25_score = bm25_scores.get(doc_id, 0)
            
            hybrid_score = BM25HybridScore.combine_scores(
                vector_score=vector_score,
                bm25_score=bm25_score,
                vector_weight=vector_weight,
                bm25_weight=bm25_weight
            )
            
            # Find document details from original results
            doc_details = (
                next((r for r in vector_results if r['id'] == doc_id), None) or
                next((r for r in bm25_results if r['id'] == doc_id), None) or
                {'id': doc_id}
            )
            
            hybrid_results.append({
                **doc_details,
                'hybrid_score': hybrid_score,
                'vector_score': vector_score,
                'bm25_score': bm25_score
            })
        
        # Sort by hybrid score
        hybrid_results.sort(key=lambda x: x['hybrid_score'], reverse=True)
        
        return hybrid_results[:top_k]
