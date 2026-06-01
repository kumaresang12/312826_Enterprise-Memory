"""
Query Normalization and Hashing Utility

This module provides utilities for normalizing and hashing user queries to generate
deterministic and collision-safe cache keys for Redis caching in the retrieval system.

Features:
- Query normalization (lowercase, punctuation removal, whitespace trimming)
- Deterministic hashing using SHA-256
- Cache key generation for tenant-aware caching
"""

import hashlib
import re
import unicodedata
from typing import Optional


class QueryNormalizer:
    """
    Utility class for normalizing and hashing queries for cache key generation.
    
    Normalization steps:
    1. Convert to lowercase
    2. Remove accents/diacritics
    3. Remove punctuation (except hyphens in words)
    4. Normalize whitespace (collapse multiple spaces)
    5. Strip leading/trailing whitespace
    """
    
    @staticmethod
    def normalize_query(query: str) -> str:
        """
        Normalize a query string to ensure consistent cache key generation.
        
        Args:
            query: The raw query string from the user
            
        Returns:
            Normalized query string
            
        Examples:
            >>> QueryNormalizer.normalize_query("What is   AI?!!")
            'what is ai'
            >>> QueryNormalizer.normalize_query("Café résumé")
            'cafe resume'
        """
        if not query:
            return ""

        normalized = query.lower()
        
        normalized = ''.join(
            char for char in unicodedata.normalize('NFD', normalized)
            if unicodedata.category(char) != 'Mn'
        )
        normalized = re.sub(r'[^\w\s-]', ' ', normalized)
        normalized = re.sub(r'\s+', ' ', normalized)
        normalized = normalized.strip()
        
        return normalized
    
    @staticmethod
    def hash_query(normalized_query: str) -> str:
        """
        Generate a deterministic SHA-256 hash of the normalized query.
        
        Args:
            normalized_query: The normalized query string
            
        Returns:
            Hexadecimal hash string (64 characters)
            
        Examples:
            >>> QueryNormalizer.hash_query("what is ai")
            'a5f3c6b2...'  # 64 character hex string
        """
        if not normalized_query:
            return hashlib.sha256(b"").hexdigest()
        query_bytes = normalized_query.encode('utf-8')
        
        hash_obj = hashlib.sha256(query_bytes)
        
        return hash_obj.hexdigest()
    
    @staticmethod
    def generate_cache_key(
        tenant_id: str,
        classification_context: str,
        language: str,
        query: str,
        retrieval_method: str,
        top_k: int,
        ingestion_id: str | list[str] | None = None,
        version: Optional[int] = None,
        source_id: Optional[str] = None,
        rerank_enabled: Optional[bool] = None,
        similarity_threshold: Optional[float] = None,
    ) -> str:
        """
        Generate a tenant-aware, collision-safe cache key for retrieval results.
        
        Cache key structure:
        em:cache:{tenant_id}:{classification_context}:{language}:{retrieval_method}:{top_k}:{query_hash}[:ingestion_id][:version][:source_id][:rerank][:threshold]
        
        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context (e.g., 'unclassified', 'confidential')
            language: Language code (e.g., 'en', 'es')
            query: User query string (will be normalized and hashed)
            retrieval_method: Retrieval method ('semantic' or 'hybrid')
            top_k: Number of results to retrieve
            ingestion_id: Optional ingestion ID filter as a single ID or list of IDs
                (used for cache invalidation)
            version: Optional specific version filter
            source_id: Optional source/project ID filter
            rerank_enabled: Optional reranking configuration (True/False/None)
            similarity_threshold: Optional retrieval similarity threshold
            
        Returns:
            Cache key string
            
        Examples:
            >>> QueryNormalizer.generate_cache_key(
            ...     tenant_id="tenant-123",
            ...     classification_context="unclassified",
            ...     language="en",
            ...     query="What is AI?",
            ...     retrieval_method="hybrid",
            ...     top_k=10,
            ...     rerank_enabled=True
            ... )
            'em:cache:tenant-123:unclassified:en:hybrid:10:a5f3c6b2...:rerank:1'
        """
        normalized_query = QueryNormalizer.normalize_query(query)
        query_hash = QueryNormalizer.hash_query(normalized_query)
        
        # Build base cache key
        key_parts = [
            "em",  
            "cache", 
            tenant_id,
            classification_context,
            language,
            retrieval_method,
            str(top_k),
            query_hash,
        ]
        
        normalized_ingestion_ids: list[str] = []
        if isinstance(ingestion_id, str):
            if ingestion_id:
                normalized_ingestion_ids = [ingestion_id]
        elif isinstance(ingestion_id, list):
            normalized_ingestion_ids = [item for item in ingestion_id if item]

        if normalized_ingestion_ids:
            # Canonicalize list-form ingestion filters so equivalent requests share one key.
            canonical_ingestion_ids = sorted(normalized_ingestion_ids)
            key_parts.append(f"ing:{','.join(canonical_ingestion_ids)}")
        
        if version is not None:
            key_parts.append(f"ver:{version}")
        
        if source_id:
            key_parts.append(f"src:{source_id}")
        
        if rerank_enabled is not None:
            key_parts.append(f"rerank:{1 if rerank_enabled else 0}")

        if similarity_threshold is not None:
            threshold_value = f"{float(similarity_threshold):.6f}".rstrip("0").rstrip(".")
            key_parts.append(f"thr:{threshold_value}")
        
        cache_key = ":".join(key_parts)
        
        return cache_key
    
    @staticmethod
    def extract_query_from_cache_key(cache_key: str) -> Optional[str]:
        """
        Extract the query hash from a cache key (for debugging/logging purposes).
        
        Args:
            cache_key: The cache key string
            
        Returns:
            Query hash string if found, None otherwise
        """
        parts = cache_key.split(":")
        if len(parts) >= 8:
            return parts[7]
        return None
