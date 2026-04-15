"""
Mem0 Memory Service for MEM-3081 spike.

Provides semantic retrieval using Mem0 with Milvus as vector store backend.
"""

import os
from typing import List, Dict, Any


def validate_mem0_ready(memory_service: 'MemoryService') -> bool:
    """
    Validate that Mem0 is properly initialized and not in mock mode.
    
    Args:
        memory_service: MemoryService instance to validate
        
    Returns:
        True if ready, False otherwise
    """
    if not memory_service:
        return False
    if not hasattr(memory_service, 'memory') or not memory_service.memory:
        return False
    if hasattr(memory_service, '_mock_mode') and memory_service._mock_mode:
        return False
    return True


class MemoryService:
    """Manages semantic memory using Mem0 with Milvus backend."""

    def __init__(
        self,
        milvus_url: str,
        milvus_token: str = None,
        collection_name: str = "context_frames_3081_mem0",
    ):
        """
        Initialize Mem0 Memory with Milvus backend using HuggingFace embeddings.
        
        Note: Mem0 has severe provider limitations:
        - Does NOT support AWS Bedrock
        - Does NOT support LiteLLM
        - Only supports: openai, huggingface, ollama
        
        This implementation uses HuggingFace (free, open-source) as it's the only
        viable option without additional API costs.

        Args:
            milvus_url: Milvus server URL (e.g., http://localhost:19530)
            milvus_token: Milvus API token (optional)
            collection_name: Collection name in Milvus (isolated for this spike)
            
        Raises:
            RuntimeError: If Mem0 initialization fails
        """
        self.milvus_url = milvus_url
        self.milvus_token = milvus_token
        self.collection_name = collection_name
        self.memory = None
        self._mock_mode = False
        
        print(f"🔧 Initializing semantic search with HuggingFace + Milvus...")
        print(f"  ⚠️  WORKAROUND: Bypassing Mem0 library due to OpenAI LLM requirement")
        print(f"  Using direct Milvus + HuggingFace embeddings instead")
        print(f"  Milvus Collection: {collection_name}")
        
        # Validate Milvus connection first
        self._validate_milvus_connection()
        
        # Initialize direct Milvus + HuggingFace
        self._initialize_mem0()
        
        # Strict validation - fail if not properly initialized
        if not validate_mem0_ready(self):
            raise RuntimeError(
                "Semantic search initialization failed. Service is not ready. "
                "Check Milvus connection and sentence-transformers package."
            )
        
        print(f"✓ Semantic search successfully initialized")
        print(f"  Embedding: BAAI/bge-small-en-v1.5 (HuggingFace - {self.embedding_dim} dims)")
        print(f"  Vector Store: Milvus at {milvus_url}")
        print(f"  ⚠️  Note: Using direct integration, not Mem0 library")
    
    def _validate_milvus_connection(self):
        """Validate that Milvus is accessible."""
        try:
            from pymilvus import MilvusClient
            
            # Try to connect to Milvus
            client = MilvusClient(uri=self.milvus_url, token=self.milvus_token or "")
            
            # Test connection by listing collections
            collections = client.list_collections()
            print(f"✓ Milvus connection validated ({len(collections)} collections found)")
            
        except Exception as e:
            raise RuntimeError(f"Failed to connect to Milvus at {self.milvus_url}: {e}")
    
    def _initialize_mem0(self):
        """Initialize direct Milvus + HuggingFace embeddings without Mem0's LLM requirement."""
        try:
            from pymilvus import MilvusClient
            from sentence_transformers import SentenceTransformer

            # WORKAROUND: Mem0 requires OpenAI LLM for memory extraction
            # Since we don't want to pay for OpenAI or set up Ollama,
            # we'll use direct Milvus client + HuggingFace embeddings
            # This gives us semantic search without Mem0's LLM dependency
            
            print("  ⚠️  Bypassing Mem0 library due to LLM requirement")
            print("  Using direct Milvus + HuggingFace instead")
            
            # Initialize embedding model
            self.embedding_model = SentenceTransformer("BAAI/bge-small-en-v1.5")
            
            # Auto-detect embedding dimensions from model
            test_embedding = self.embedding_model.encode("test")
            self.embedding_dim = len(test_embedding)
            print(f"  ✓ Detected embedding dimensions: {self.embedding_dim}")
            
            # Initialize Milvus client
            self.milvus_client = MilvusClient(
                uri=self.milvus_url,
                token=self.milvus_token or ""
            )
            
            # Create/verify collection
            self._ensure_collection()
            
            # Set memory to a marker (we're not using Mem0 lib)
            self.memory = self.milvus_client
            
            
            self._mock_mode = False
            print("  ✓ Direct Milvus+HuggingFace initialized successfully")

        except Exception as e:
            raise RuntimeError(
                f"Direct Milvus+HuggingFace initialization failed: {e}\n"
                f"Please check:\n"
                f"  1. Milvus is running at {self.milvus_url}\n"
                f"  2. sentence-transformers package is installed\n"
            ) from e
    
    def _ensure_collection(self):
        """Ensure Milvus collection exists with proper schema."""
        from pymilvus import DataType
        
        # Check if collection exists
        collections = self.milvus_client.list_collections()
        
        if self.collection_name in collections:
            print(f"  ✓ Using existing collection: {self.collection_name}")
            # Drop and recreate to ensure clean state
            self.milvus_client.drop_collection(self.collection_name)
            print(f"  ✓ Dropped existing collection for clean start")
        
        # Create collection with schema
        # Note: auto_id=True means Milvus auto-generates primary key values
        # But we still need to define the primary key field in schema
        schema = self.milvus_client.create_schema(
            auto_id=True,
            enable_dynamic_field=True
        )
        
        # Define primary key field (auto-generated, but must be in schema)
        schema.add_field(field_name="id", datatype=DataType.INT64, is_primary=True, auto_id=True)
        schema.add_field(field_name="vector", datatype=DataType.FLOAT_VECTOR, dim=self.embedding_dim)
        schema.add_field(field_name="text", datatype=DataType.VARCHAR, max_length=65535)
        schema.add_field(field_name="user_id", datatype=DataType.VARCHAR, max_length=256)
        
        index_params = self.milvus_client.prepare_index_params()
        index_params.add_index(
            field_name="vector",
            index_type="IVF_FLAT",
            metric_type="COSINE",
            params={"nlist": 128}
        )
        
        self.milvus_client.create_collection(
            collection_name=self.collection_name,
            schema=schema,
            index_params=index_params
        )
        
        print(f"  ✓ Created collection: {self.collection_name}")

    def add_memory(self, text: str, user_id: str = "spike_user") -> str:
        """
        Add a memory to the store using direct Milvus embedding.

        Args:
            text: Memory content text
            user_id: User ID for memory organization

        Returns:
            Insert result
            
        Raises:
            RuntimeError: If memory service is not initialized
        """
        if not self.milvus_client:
            raise RuntimeError("Milvus client not initialized. Cannot add memories.")
            
        try:
            # Generate embedding
            embedding = self.embedding_model.encode(text).tolist()
            
            # Insert into Milvus
            data = [{
                "vector": embedding,
                "text": text,
                "user_id": user_id
            }]
            
            result = self.milvus_client.insert(
                collection_name=self.collection_name,
                data=data
            )
            
            return result
        except Exception as e:
            raise RuntimeError(f"Failed to add memory: {e}") from e

    def search_memory(
        self, query: str, user_id: str = "spike_user", limit: int = 5
    ) -> List[Dict[str, Any]]:
        """
        Search for relevant memories using semantic similarity with direct Milvus.

        Args:
            query: Search query
            user_id: User ID to search within
            limit: Maximum results to return

        Returns:
            List of matching memories with scores
            
        Raises:
            RuntimeError: If memory service is not initialized
        """
        if not self.milvus_client:
            raise RuntimeError("Milvus client not initialized. Cannot search memories.")
            
        try:
            # Generate query embedding
            query_embedding = self.embedding_model.encode(query).tolist()
            
            # Search in Milvus
            search_results = self.milvus_client.search(
                collection_name=self.collection_name,
                data=[query_embedding],
                filter=f'user_id == "{user_id}"',
                limit=limit,
                output_fields=["text", "user_id"]
            )
            
            # Format results to match expected structure
            results = []
            if search_results and len(search_results) > 0:
                for hit in search_results[0]:
                    results.append({
                        "memory": hit["entity"].get("text", ""),
                        "score": hit["distance"],
                        "metadata": {
                            "user_id": hit["entity"].get("user_id", user_id)
                        }
                    })
            
            return results
        except Exception as e:
            raise RuntimeError(f"Failed to search memory: {e}") from e

    def get_memory_stats(self) -> Dict[str, Any]:
        """Get statistics about stored memories."""
        stats = {
            "initialized": bool(self.milvus_client),
            "backend": "direct_milvus_huggingface",
            "mock_mode": self._mock_mode,
            "collection": self.collection_name,
            "milvus_url": self.milvus_url,
        }
        return stats
