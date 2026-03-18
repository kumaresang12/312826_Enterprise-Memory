"""
Retrieval Service
Handles the different retrieval strategies (Options A, B, C) for multimodal image search
"""

import logging
import base64
from io import BytesIO
from typing import Optional
from fastapi import UploadFile, HTTPException
from PIL import Image

from src.schema.models import RetrievalResponse

logger = logging.getLogger(__name__)


class RetrievalService:
    """Service for managing different retrieval pipelines (Options A, B, C)"""
    
    def __init__(
        self,
        multimodal_embedding_service,
        text_embedding_service,
        milvus_service
    ):
        """
        Initialize the Retrieval Service
        
        Args:
            multimodal_embedding_service: Service for generating multimodal embeddings
            text_embedding_service: Service for generating text embeddings
            milvus_service: Service for Milvus vector database operations
        """
        self.multimodal_embedding_service = multimodal_embedding_service
        self.text_embedding_service = text_embedding_service
        self.milvus_service = milvus_service
    
    async def retrieve_option_a(
        self, 
        file: UploadFile, 
        collection_name: str, 
        top_k: int
    ) -> RetrievalResponse:
        """
        Option A: Multimodal Image-based Retrieval
        
        1. Reads query image file
        2. Converts to base64
        3. Generates embedding using Cohere embed-v4:0 via LiteLLM proxy
        4. Searches Milvus for similar images
        
        Args:
            file: Uploaded query image file
            collection_name: Target Milvus collection to search
            top_k: Number of results to return
            
        Returns:
            RetrievalResponse with search results and metadata
        """
        image_content = await file.read()
        logger.info(f"Processing Option A - Multimodal Retrieval ({len(image_content)} bytes)")
        
        # Validate image
        try:
            image = Image.open(BytesIO(image_content))
            logger.info(f"Query image format: {image.format}, size: {image.size}, mode: {image.mode}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {str(e)}")
        
        # Convert to base64
        base64_image = base64.b64encode(image_content).decode('utf-8')
        
        # Generate query embedding
        logger.info("Generating query image embedding...")
        query_embedding = self.multimodal_embedding_service.generate_image_embedding(base64_image)
        
        if not query_embedding:
            raise HTTPException(status_code=500, detail="Failed to generate query embedding")
        
        logger.info(f"Generated query embedding with dimension: {len(query_embedding)}")
        
        # Search in Milvus
        logger.info(f"Searching in {collection_name} for top {top_k} results...")
        search_results = self.milvus_service.search(
            collection_name=collection_name,
            query_vector=query_embedding,
            top_k=top_k
        )
        
        logger.info(f"Found {len(search_results)} results")
        
        return RetrievalResponse(
            option_used="A",
            message=f"Successfully retrieved {len(search_results)} results using multimodal image search",
            results=search_results
        )
    
    async def retrieve_option_b(
        self, 
        query_text: str, 
        collection_name: str, 
        top_k: int
    ) -> RetrievalResponse:
        """
        Option B: Text-based Retrieval
        
        1. Takes user's text query
        2. Generates embedding using Cohere embed-multilingual-v3
        3. Searches Milvus for similar OCR-extracted text
        
        Args:
            query_text: User's search query text
            collection_name: Target Milvus collection to search
            top_k: Number of results to return
            
        Returns:
            RetrievalResponse with search results and metadata
        """
        logger.info(f"Processing Option B - Text-based Retrieval (query: '{query_text[:50]}...')")
        
        # Validate query text
        if not query_text or len(query_text.strip()) == 0:
            raise HTTPException(status_code=400, detail="Query text cannot be empty")
        
        # Generate text embedding for query
        logger.info("Generating query text embedding...")
        try:
            query_embedding = self.text_embedding_service.generate_embedding(query_text)
            
            if not query_embedding:
                raise HTTPException(status_code=500, detail="Failed to generate query text embedding")
            
            logger.info(f"Generated query text embedding with dimension: {len(query_embedding)}")
            
        except Exception as e:
            logger.error(f"Text embedding generation failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Text embedding failed: {str(e)}")
        
        # Search in Milvus
        logger.info(f"Searching in {collection_name} for top {top_k} results...")
        search_results = self.milvus_service.search(
            collection_name=collection_name,
            query_vector=query_embedding,
            top_k=top_k
        )
        
        logger.info(f"Found {len(search_results)} results")
        
        return RetrievalResponse(
            option_used="B",
            message=f"Successfully retrieved {len(search_results)} results using text-based search",
            results=search_results
        )
    
    async def retrieve_option_c(
        self,
        file: Optional[UploadFile], 
        query_text: Optional[str], 
        collection_name: str, 
        top_k: int
    ) -> RetrievalResponse:
        """
        Option C: Hybrid Retrieval using Multi-Vector Search
        
        1. Generates multimodal embedding if image provided
        2. Generates text embedding if query text provided
        3. Performs hybrid search across both vector fields in Milvus
        4. Returns results with weighted combination of scores
        
        Supports:
        - Image-only query (multimodal embedding)
        - Text-only query (text embedding)
        - Image + Text query (both embeddings for maximum accuracy)
        
        Args:
            file: Optional uploaded query image file
            query_text: Optional user's search query text
            collection_name: Target Milvus collection to search
            top_k: Number of results to return
            
        Returns:
            RetrievalResponse with search results and metadata
        """
        logger.info(f"Processing Option C - Hybrid Retrieval (image={file is not None}, text={query_text is not None})")
        
        multimodal_embedding = None
        text_embedding = None
        
        # Generate multimodal embedding if image provided
        if file:
            image_content = await file.read()
            logger.info(f"Processing query image ({len(image_content)} bytes)")
            
            # Validate image
            try:
                image = Image.open(BytesIO(image_content))
                logger.info(f"Query image format: {image.format}, size: {image.size}, mode: {image.mode}")
            except Exception as e:
                raise HTTPException(status_code=400, detail=f"Invalid image file: {str(e)}")
            
            # Convert to base64
            base64_image = base64.b64encode(image_content).decode('utf-8')
            
            # Generate embedding for query image
            logger.info("Generating query multimodal embedding...")
            multimodal_embedding = self.multimodal_embedding_service.generate_image_embedding(base64_image)
            
            if not multimodal_embedding:
                raise HTTPException(status_code=500, detail="Failed to generate query multimodal embedding")
            
            logger.info(f"Generated query multimodal embedding with dimension: {len(multimodal_embedding)}")
        
        # Generate text embedding if query text provided
        if query_text:
            # Validate query text
            if len(query_text.strip()) == 0:
                raise HTTPException(status_code=400, detail="Query text cannot be empty")
            
            logger.info(f"Processing query text: '{query_text[:50]}...'")
            
            # Generate text embedding for query
            logger.info("Generating query text embedding...")
            try:
                text_embedding = self.text_embedding_service.generate_embedding(query_text)
                
                if not text_embedding:
                    raise HTTPException(status_code=500, detail="Failed to generate query text embedding")
                
                logger.info(f"Generated query text embedding with dimension: {len(text_embedding)}")
                
            except Exception as e:
                logger.error(f"Text embedding generation failed: {e}", exc_info=True)
                raise HTTPException(status_code=500, detail=f"Text embedding failed: {str(e)}")
        
        # Perform hybrid search in Milvus
        logger.info(f"Performing hybrid search in {collection_name} for top {top_k} results...")
        
        try:
            search_results = self.milvus_service.hybrid_search(
                collection_name=collection_name,
                multimodal_vector=multimodal_embedding,
                text_vector=text_embedding,
                top_k=top_k,
                weights=[0.6, 0.4]  # 60% multimodal, 40% text
            )
            
            logger.info(f"Found {len(search_results)} results using hybrid search")
            
            # Determine query type for response message
            if multimodal_embedding and text_embedding:
                query_type = "hybrid (image + text)"
            elif multimodal_embedding:
                query_type = "image-based"
            else:
                query_type = "text-based"
            
            return RetrievalResponse(
                option_used="C",
                message=f"Successfully retrieved {len(search_results)} results using {query_type} hybrid search",
                results=search_results
            )
            
        except Exception as e:
            logger.error(f"Hybrid search failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Hybrid search failed: {str(e)}")
