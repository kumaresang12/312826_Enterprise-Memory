"""
Milvus Service for Vector Storage and Retrieval
Handles storage and search of multimodal embeddings
"""

import logging
from typing import List, Dict, Any, Optional
from pymilvus import (
    connections,
    Collection,
    CollectionSchema,
    FieldSchema,
    DataType,
    utility
)

logger = logging.getLogger(__name__)


class MilvusService:
    """Service for managing Milvus vector database operations"""
    
    def __init__(
        self,
        uri: str = "http://localhost:19530",
        token: str = None,
        db_name: str = "default"
    ):
        """
        Initialize Milvus Service
        
        Args:
            uri: Milvus server URI
            token: Authentication token
            db_name: Database name (default: "default")
        """
        self.uri = uri
        self.token = token
        self.db_name = db_name
        
        # Connect to Milvus
        try:
            connections.connect(
                alias="default",
                uri=uri,
                token=token,
                db_name=db_name
            )
            logger.info(f"✓ Connected to Milvus at {uri}, database: {db_name}")
        except Exception as e:
            logger.error(f"Failed to connect to Milvus: {str(e)}")
            raise
    
    def create_collection(
        self,
        collection_name: str,
        dim: int = 1024,
        description: str = "Multimodal image embeddings",
        include_text_field: bool = False
    ):
        """
        Create a new collection for storing embeddings
        
        Args:
            collection_name: Name of the collection
            dim: Dimension of embeddings (default: 1024 for Cohere embed-v4)
            description: Collection description
            include_text_field: Whether to include extracted_text field (for OCR collections)
        """
        try:
            # Check if collection already exists
            if utility.has_collection(collection_name):
                logger.info(f"Collection '{collection_name}' already exists")
                return
            
            # Special handling for hybrid_embedding collection (Option C)
            if collection_name == "hybrid_embedding":
                self._create_hybrid_collection(collection_name, description)
                return
            
            # Define schema for single-vector collections (Options A & B)
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
                FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=dim),
                FieldSchema(name="image_name", dtype=DataType.VARCHAR, max_length=500),
                FieldSchema(name="content_type", dtype=DataType.VARCHAR, max_length=100)
            ]
            
            # Add extracted_text field for OCR collections
            if include_text_field:
                fields.append(
                    FieldSchema(name="extracted_text", dtype=DataType.VARCHAR, max_length=65535)
                )
                # Add chunk metadata fields
                fields.append(
                    FieldSchema(name="chunk_index", dtype=DataType.INT64)
                )
                fields.append(
                    FieldSchema(name="total_chunks", dtype=DataType.INT64)
                )
            
            schema = CollectionSchema(
                fields=fields,
                description=description
            )
            
            # Create collection
            collection = Collection(
                name=collection_name,
                schema=schema
            )
            
            # Create index on vector field
            index_params = {
                "index_type": "HNSW",
                "metric_type": "COSINE",
                "params": {
                    "M": 16,
                    "efConstruction": 256
                }
            }
            collection.create_index(
                field_name="vector",
                index_params=index_params
            )
            
            logger.info(f"✓ Created collection '{collection_name}' with dimension {dim}")
            
        except Exception as e:
            logger.error(f"Failed to create collection: {str(e)}")
            raise
    
    def _create_hybrid_collection(self, collection_name: str, description: str):
        """
        Create a dual-vector collection for Option C (Hybrid Strategy)
        
        Args:
            collection_name: Name of the collection
            description: Collection description
        """
        try:
            # Define schema with two vector fields
            fields = [
                FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
                FieldSchema(name="multimodal_vector", dtype=DataType.FLOAT_VECTOR, dim=1536),
                FieldSchema(name="text_vector", dtype=DataType.FLOAT_VECTOR, dim=1024),
                FieldSchema(name="image_name", dtype=DataType.VARCHAR, max_length=500),
                FieldSchema(name="content_type", dtype=DataType.VARCHAR, max_length=100),
                FieldSchema(name="extracted_text", dtype=DataType.VARCHAR, max_length=65535)
            ]
            
            schema = CollectionSchema(
                fields=fields,
                description=description
            )
            
            # Create collection
            collection = Collection(
                name=collection_name,
                schema=schema
            )
            
            # Create indexes for both vector fields
            index_params = {
                "index_type": "HNSW",
                "metric_type": "COSINE",
                "params": {
                    "M": 16,
                    "efConstruction": 256
                }
            }
            
            # Index multimodal_vector
            collection.create_index(
                field_name="multimodal_vector",
                index_params=index_params
            )
            logger.info(f"✓ Created index on multimodal_vector")
            
            # Index text_vector
            collection.create_index(
                field_name="text_vector",
                index_params=index_params
            )
            logger.info(f"✓ Created index on text_vector")
            
            logger.info(f"✓ Created hybrid collection '{collection_name}' with dual vectors (1536 + 1024 dims)")
            
        except Exception as e:
            logger.error(f"Failed to create hybrid collection: {str(e)}")
            raise
    
    def insert(
        self,
        collection_name: str,
        entities: List[Dict[str, Any]]
    ):
        """
        Insert embeddings into collection
        
        Args:
            collection_name: Name of the collection
            entities: List of entities to insert, each with 'vector' or dual vectors, 'image_name', 
                     'content_type', and optionally 'extracted_text'
        """
        try:
            collection = Collection(collection_name)
            
            # Get collection schema to check which fields exist
            schema = collection.schema
            field_names = [field.name for field in schema.fields]
            
            # Check if this is a hybrid collection (dual-vector)
            is_hybrid = "multimodal_vector" in field_names and "text_vector" in field_names
            
            if is_hybrid:
                # Prepare data for hybrid collection
                multimodal_vectors = [entity["multimodal_vector"] for entity in entities]
                text_vectors = [entity["text_vector"] for entity in entities]
                image_names = [entity.get("image_name", "unknown") for entity in entities]
                content_types = [entity.get("content_type", "unknown") for entity in entities]
                extracted_texts = [entity.get("extracted_text", "") for entity in entities]
                
                data = [
                    multimodal_vectors,
                    text_vectors,
                    image_names,
                    content_types,
                    extracted_texts
                ]
            else:
                # Prepare data for single-vector collections
                vectors = [entity["vector"] for entity in entities]
                image_names = [entity.get("image_name", "unknown") for entity in entities]
                content_types = [entity.get("content_type", "unknown") for entity in entities]
                
                data = [
                    vectors,
                    image_names,
                    content_types
                ]
            
            # Add extracted_text if the field exists in schema (for non-hybrid collections)
            if "extracted_text" in field_names and not is_hybrid:
                extracted_texts = [entity.get("extracted_text", "") for entity in entities]
                data.append(extracted_texts)
            
            # Add chunk_index if the field exists in schema
            if "chunk_index" in field_names:
                chunk_indices = [entity.get("chunk_index", 0) for entity in entities]
                data.append(chunk_indices)
            
            # Add total_chunks if the field exists in schema
            if "total_chunks" in field_names:
                total_chunks = [entity.get("total_chunks", 1) for entity in entities]
                data.append(total_chunks)
            
            # Insert data
            result = collection.insert(data)
            collection.flush()
            
            logger.info(f"✓ Inserted {len(entities)} entities into '{collection_name}'")
            return result
            
        except Exception as e:
            logger.error(f"Failed to insert data: {str(e)}")
            raise
    
    def search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        output_fields: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Search for similar vectors in collection
        
        Args:
            collection_name: Name of the collection
            query_vector: Query embedding vector
            top_k: Number of results to return
            output_fields: Fields to return (default: all)
            
        Returns:
            List of search results with scores and metadata
        """
        try:
            collection = Collection(collection_name)
            collection.load()
            
            # Get collection schema to check available fields
            schema = collection.schema
            available_fields = [field.name for field in schema.fields if field.name not in ["id", "vector"]]
            
            # Default output fields - use all non-vector fields
            if output_fields is None:
                output_fields = available_fields
            
            # Search parameters
            search_params = {
                "metric_type": "COSINE",
                "params": {
                    "ef": 128
                }
            }
            
            # Perform search
            results = collection.search(
                data=[query_vector],
                anns_field="vector",
                param=search_params,
                limit=top_k,
                output_fields=output_fields
            )
            
            # Format results
            formatted_results = []
            for hits in results:
                for hit in hits:
                    result = {
                        "id": hit.id,
                        "distance": hit.distance,
                        "score": hit.distance,  # COSINE distance (higher is more similar)
                    }
                    # Add output fields
                    for field in output_fields:
                        result[field] = hit.entity.get(field)
                    
                    formatted_results.append(result)
            
            logger.info(f"✓ Found {len(formatted_results)} similar vectors in '{collection_name}'")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Failed to search: {str(e)}")
            raise
    
    def hybrid_search(
        self,
        collection_name: str,
        multimodal_vector: Optional[List[float]] = None,
        text_vector: Optional[List[float]] = None,
        top_k: int = 5,
        weights: List[float] = [0.6, 0.4],
        output_fields: List[str] = None
    ) -> List[Dict[str, Any]]:
        """
        Perform hybrid search across multiple vector fields (for Option C)
        
        Args:
            collection_name: Name of the hybrid collection
            multimodal_vector: Query multimodal embedding (optional)
            text_vector: Query text embedding (optional)
            top_k: Number of results to return
            weights: Weights for [multimodal, text] scores (default: [0.6, 0.4])
            output_fields: Fields to return (default: all)
            
        Returns:
            List of search results with combined scores and metadata
        """
        try:
            from pymilvus import AnnSearchRequest, WeightedRanker
            
            collection = Collection(collection_name)
            collection.load()
            
            # Default output fields
            if output_fields is None:
                output_fields = ["image_name", "content_type", "extracted_text"]
            
            search_requests = []
            search_params = {
                "metric_type": "COSINE",
                "params": {"ef": 128}
            }
            
            # Add multimodal search if vector provided
            if multimodal_vector:
                multimodal_req = AnnSearchRequest(
                    data=[multimodal_vector],
                    anns_field="multimodal_vector",
                    param=search_params,
                    limit=top_k
                )
                search_requests.append(multimodal_req)
                logger.info("Added multimodal vector to hybrid search")
            
            # Add text search if vector provided
            if text_vector:
                text_req = AnnSearchRequest(
                    data=[text_vector],
                    anns_field="text_vector",
                    param=search_params,
                    limit=top_k
                )
                search_requests.append(text_req)
                logger.info("Added text vector to hybrid search")
            
            if not search_requests:
                raise ValueError("At least one vector (multimodal or text) must be provided")
            
            # Adjust weights if only one vector provided
            if len(search_requests) == 1:
                weights = [1.0]
            
            # Perform hybrid search with weighted ranking
            results = collection.hybrid_search(
                reqs=search_requests,
                rerank=WeightedRanker(*weights),
                limit=top_k,
                output_fields=output_fields
            )
            
            # Format results
            formatted_results = []
            for hits in results:
                for hit in hits:
                    result = {
                        "id": hit.id,
                        "distance": hit.distance,
                        "score": hit.distance,  # COSINE distance (higher is more similar)
                    }
                    # Add output fields
                    for field in output_fields:
                        result[field] = hit.entity.get(field)
                    
                    formatted_results.append(result)
            
            logger.info(f"✓ Hybrid search found {len(formatted_results)} results (weights: {weights})")
            return formatted_results
            
        except Exception as e:
            logger.error(f"Failed to perform hybrid search: {str(e)}")
            raise
    
    def list_collections(self) -> List[str]:
        """List all collections in the database"""
        try:
            collections = utility.list_collections()
            logger.info(f"Found {len(collections)} collections")
            return collections
        except Exception as e:
            logger.error(f"Failed to list collections: {str(e)}")
            raise
    
    def drop_collection(self, collection_name: str):
        """Delete a collection"""
        try:
            if utility.has_collection(collection_name):
                utility.drop_collection(collection_name)
                logger.info(f"✓ Dropped collection '{collection_name}'")
            else:
                logger.warning(f"Collection '{collection_name}' does not exist")
        except Exception as e:
            logger.error(f"Failed to drop collection: {str(e)}")
            raise
    
    def get_collection_stats(self, collection_name: str) -> Dict[str, Any]:
        """Get statistics for a collection"""
        try:
            collection = Collection(collection_name)
            stats = {
                "name": collection_name,
                "num_entities": collection.num_entities,
                "description": collection.description
            }
            logger.info(f"Collection '{collection_name}': {stats['num_entities']} entities")
            return stats
        except Exception as e:
            logger.error(f"Failed to get collection stats: {str(e)}")
            raise
    
    def __del__(self):
        """Disconnect from Milvus on cleanup"""
        try:
            connections.disconnect("default")
            logger.info("Disconnected from Milvus")
        except:
            pass
