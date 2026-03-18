"""
Milvus Vector Store Module

This module provides a unified interface for Milvus vector database operations:
- Collection management (create, drop, list)
- Document ingestion with embeddings
- Semantic search
- Metadata filtering
"""

from typing import List, Dict, Any, Optional, Union
from dataclasses import dataclass
import numpy as np

from pymilvus import (
    connections,
    FieldSchema,
    CollectionSchema,
    DataType,
    Collection,
    utility,
    MilvusException
)


@dataclass
class SearchResult:
    """Represents a search result with score and metadata."""
    id: int
    score: float
    text: str
    source: str
    chunk_type: str
    strategy: str
    metadata: Dict[str, Any]


class MilvusVectorStore:
    """
    Milvus Vector Store for document storage and retrieval.
    
    This class manages Milvus collections for storing document chunks
    with their embeddings and metadata.
    """
    
    # Default schema configuration
    DEFAULT_EMBEDDING_DIM = 1024  # Cohere embed-multilingual-v3
    MAX_VARCHAR_LENGTH = 65535
    
    def __init__(
        self,
        collection_name: str = "document_chunks",
        embedding_dim: int = DEFAULT_EMBEDDING_DIM,
        host: str = "localhost",
        port: str = "19530"
    ):
        """
        Initialize the Milvus vector store.
        
        Args:
            collection_name: Name of the Milvus collection
            embedding_dim: Dimension of embeddings
            host: Milvus server host
            port: Milvus server port
        """
        self.collection_name = collection_name
        self.embedding_dim = embedding_dim
        self.host = host
        self.port = port
        self.collection: Optional[Collection] = None
        self._connected = False
    
    def connect(self) -> bool:
        """
        Connect to Milvus server.
        
        Returns:
            True if connection successful
        """
        try:
            print(f"[MilvusVectorStore] Connecting to {self.host}:{self.port}...")
            connections.connect(
                alias="default",
                host=self.host,
                port=self.port
            )
            self._connected = True
            print("[MilvusVectorStore] Connected successfully")
            return True
        except Exception as e:
            print(f"[MilvusVectorStore] Connection failed: {e}")
            raise
    
    def disconnect(self):
        """Disconnect from Milvus server."""
        try:
            connections.disconnect("default")
            self._connected = False
            print("[MilvusVectorStore] Disconnected")
        except Exception as e:
            print(f"[MilvusVectorStore] Disconnect error: {e}")
    
    def create_collection(
        self,
        drop_existing: bool = False,
        index_params: Optional[Dict] = None
    ) -> Collection:
        """
        Create or get the Milvus collection.
        
        Args:
            drop_existing: Drop existing collection if True
            index_params: Custom index parameters
        
        Returns:
            Milvus Collection object
        """
        if not self._connected:
            self.connect()
        
        # Drop existing if requested
        if drop_existing and utility.has_collection(self.collection_name):
            print(f"[MilvusVectorStore] Dropping existing collection: {self.collection_name}")
            utility.drop_collection(self.collection_name)
        
        # Create collection if doesn't exist
        if not utility.has_collection(self.collection_name):
            print(f"[MilvusVectorStore] Creating collection: {self.collection_name}")
            
            # Define schema
            fields = [
                FieldSchema(
                    name="id",
                    dtype=DataType.INT64,
                    is_primary=True,
                    auto_id=True
                ),
                FieldSchema(
                    name="embedding",
                    dtype=DataType.FLOAT_VECTOR,
                    dim=self.embedding_dim
                ),
                FieldSchema(
                    name="text",
                    dtype=DataType.VARCHAR,
                    max_length=self.MAX_VARCHAR_LENGTH
                ),
                FieldSchema(
                    name="source",
                    dtype=DataType.VARCHAR,
                    max_length=512
                ),
                FieldSchema(
                    name="chunk_type",
                    dtype=DataType.VARCHAR,
                    max_length=50
                ),
                FieldSchema(
                    name="strategy",
                    dtype=DataType.VARCHAR,
                    max_length=50
                ),
                FieldSchema(
                    name="chunk_index",
                    dtype=DataType.INT64
                ),
                FieldSchema(
                    name="metadata_json",
                    dtype=DataType.VARCHAR,
                    max_length=4096
                )
            ]
            
            schema = CollectionSchema(
                fields=fields,
                description="Document chunks with embeddings for RAG"
            )
            
            self.collection = Collection(
                name=self.collection_name,
                schema=schema
            )
            
            # Create index
            default_index_params = index_params or {
                "index_type": "HNSW",
                "metric_type": "IP",  # Inner Product for normalized vectors
                "params": {"M": 16, "efConstruction": 128}
            }
            
            self.collection.create_index(
                field_name="embedding",
                index_params=default_index_params
            )
            
            print(f"[MilvusVectorStore] Collection created with HNSW index")
        else:
            print(f"[MilvusVectorStore] Using existing collection: {self.collection_name}")
            self.collection = Collection(self.collection_name)
        
        # Load collection into memory
        self.collection.load()
        print(f"[MilvusVectorStore] Collection loaded")
        
        return self.collection
    
    def insert(
        self,
        embeddings: np.ndarray,
        texts: List[str],
        sources: List[str],
        chunk_types: List[str],
        strategies: List[str],
        chunk_indices: List[int],
        metadata_list: List[Dict[str, Any]]
    ) -> List[int]:
        """
        Insert documents with embeddings into Milvus.
        
        Args:
            embeddings: Numpy array of embeddings
            texts: List of text chunks
            sources: List of source identifiers
            chunk_types: List of chunk types ('text', 'table', 'code')
            strategies: List of chunking strategy names
            chunk_indices: List of chunk indices
            metadata_list: List of metadata dictionaries
        
        Returns:
            List of inserted IDs
        """
        if self.collection is None:
            raise RuntimeError("Collection not initialized. Call create_collection first.")
        
        import json
        
        # Prepare data
        data = [
            embeddings.tolist(),
            texts,
            sources,
            chunk_types,
            strategies,
            chunk_indices,
            [json.dumps(m) for m in metadata_list]
        ]
        
        print(f"[MilvusVectorStore] Inserting {len(texts)} documents...")
        
        try:
            result = self.collection.insert(data)
            self.collection.flush()
            print(f"[MilvusVectorStore] Inserted {len(result.primary_keys)} documents")
            return result.primary_keys
        except Exception as e:
            print(f"[MilvusVectorStore] Insert error: {e}")
            raise
    
    def search(
        self,
        query_embedding: np.ndarray,
        top_k: int = 5,
        filter_expr: Optional[str] = None,
        output_fields: Optional[List[str]] = None
    ) -> List[SearchResult]:
        """
        Search for similar documents.
        
        Args:
            query_embedding: Query embedding vector
            top_k: Number of results to return
            filter_expr: Optional filter expression (e.g., 'chunk_type == "code"')
            output_fields: Fields to return in results
        
        Returns:
            List of SearchResult objects
        """
        if self.collection is None:
            raise RuntimeError("Collection not initialized. Call create_collection first.")
        
        import json
        
        # Ensure query embedding is 2D
        if query_embedding.ndim == 1:
            query_embedding = query_embedding.reshape(1, -1)
        
        # Default output fields
        if output_fields is None:
            output_fields = ["text", "source", "chunk_type", "strategy", "metadata_json"]
        
        # Search parameters for HNSW
        search_params = {
            "metric_type": "IP",
            "params": {"ef": 128}
        }
        
        print(f"[MilvusVectorStore] Searching for top {top_k} results...")
        
        try:
            results = self.collection.search(
                data=query_embedding.tolist(),
                anns_field="embedding",
                param=search_params,
                limit=top_k,
                expr=filter_expr,
                output_fields=output_fields
            )
            
            search_results = []
            for hit in results[0]:
                metadata = json.loads(hit.entity.get("metadata_json", "{}"))
                search_results.append(SearchResult(
                    id=hit.id,
                    score=hit.score,
                    text=hit.entity.get("text", ""),
                    source=hit.entity.get("source", ""),
                    chunk_type=hit.entity.get("chunk_type", "text"),
                    strategy=hit.entity.get("strategy", ""),
                    metadata=metadata
                ))
            
            print(f"[MilvusVectorStore] Found {len(search_results)} results")
            return search_results
            
        except Exception as e:
            print(f"[MilvusVectorStore] Search error: {e}")
            raise
    
    def search_by_type(
        self,
        query_embedding: np.ndarray,
        chunk_type: str,
        top_k: int = 5
    ) -> List[SearchResult]:
        """
        Search for documents of a specific type (text, table, code).
        
        Args:
            query_embedding: Query embedding vector
            chunk_type: Type to filter by ('text', 'table', 'code')
            top_k: Number of results
        
        Returns:
            List of SearchResult objects
        """
        filter_expr = f'chunk_type == "{chunk_type}"'
        return self.search(query_embedding, top_k, filter_expr)
    
    def search_by_strategy(
        self,
        query_embedding: np.ndarray,
        strategy: str,
        top_k: int = 5
    ) -> List[SearchResult]:
        """
        Search for documents chunked with a specific strategy.
        
        Args:
            query_embedding: Query embedding vector
            strategy: Chunking strategy to filter by
            top_k: Number of results
        
        Returns:
            List of SearchResult objects
        """
        filter_expr = f'strategy == "{strategy}"'
        return self.search(query_embedding, top_k, filter_expr)
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """
        Get collection statistics.
        
        Returns:
            Dictionary with collection stats
        """
        if self.collection is None:
            raise RuntimeError("Collection not initialized.")
        
        stats = {
            "name": self.collection_name,
            "num_entities": self.collection.num_entities,
            "schema": str(self.collection.schema),
            "indexes": [str(idx) for idx in self.collection.indexes]
        }
        
        return stats
    
    def delete_by_source(self, source: str) -> int:
        """
        Delete all documents from a specific source.
        
        Args:
            source: Source identifier to delete
        
        Returns:
            Number of deleted documents
        """
        if self.collection is None:
            raise RuntimeError("Collection not initialized.")
        
        expr = f'source == "{source}"'
        result = self.collection.delete(expr)
        self.collection.flush()
        
        print(f"[MilvusVectorStore] Deleted documents from source: {source}")
        return result.delete_count if hasattr(result, 'delete_count') else 0
    
    def drop_collection(self) -> bool:
        """
        Drop the collection.
        
        Returns:
            True if dropped successfully
        """
        if utility.has_collection(self.collection_name):
            utility.drop_collection(self.collection_name)
            self.collection = None
            print(f"[MilvusVectorStore] Dropped collection: {self.collection_name}")
            return True
        return False
    
    def list_collections(self) -> List[str]:
        """
        List all collections in Milvus.
        
        Returns:
            List of collection names
        """
        return utility.list_collections()


def create_vector_store(
    collection_name: str = "document_chunks",
    embedding_dim: int = 1024,
    host: str = "localhost",
    port: str = "19530",
    drop_existing: bool = False
) -> MilvusVectorStore:
    """
    Factory function to create and initialize a Milvus vector store.
    
    Args:
        collection_name: Name for the collection
        embedding_dim: Embedding dimension
        host: Milvus host
        port: Milvus port
        drop_existing: Drop existing collection
    
    Returns:
        Initialized MilvusVectorStore
    """
    store = MilvusVectorStore(
        collection_name=collection_name,
        embedding_dim=embedding_dim,
        host=host,
        port=port
    )
    store.connect()
    store.create_collection(drop_existing=drop_existing)
    
    return store
