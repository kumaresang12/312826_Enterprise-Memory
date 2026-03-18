"""
Base Vector Store Adapter
Abstract base class for all vector store implementations
"""

from abc import ABC, abstractmethod
from typing import List, Dict, Any


class VectorStoreAdapter(ABC):
    """Abstract base class for vector store adapters"""
    
    @abstractmethod
    def store_embeddings(
        self,
        document_id: str,
        chunks: List[Dict[str, Any]],
        tenant_id: str
    ) -> bool:
        """
        Store embeddings in the vector store
        
        Args:
            document_id: Document identifier
            chunks: List of chunk dictionaries with chunk_id, chunk_text, chunk_embedding
            tenant_id: Tenant identifier
            
        Returns:
            True if successful, False otherwise
        """
        pass
    
    @abstractmethod
    def search_similar(
        self,
        query_embedding: List[float],
        tenant_id: str,
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Search for similar embeddings
        
        Args:
            query_embedding: Query embedding vector
            tenant_id: Tenant identifier
            top_k: Number of results to return
            
        Returns:
            List of similar chunks
        """
        pass
    
    def close(self):
        """Close connections and cleanup resources"""
        pass
