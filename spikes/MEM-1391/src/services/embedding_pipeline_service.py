"""
Embedding Pipeline Service
Handles the different embedding strategies (Options A, B, C) for multimodal image processing
"""

import logging
import base64
from io import BytesIO
from typing import List
from fastapi import UploadFile, HTTPException
from PIL import Image

from src.schema.models import EmbeddingResponse

logger = logging.getLogger(__name__)


class EmbeddingPipelineService:
    """Service for managing different embedding pipelines (Options A, B, C)"""
    
    def __init__(
        self,
        multimodal_embedding_service,
        text_embedding_service,
        ocr_service,
        milvus_service,
        chunk_size: int = 200,
        chunk_overlap: int = 50
    ):
        """
        Initialize the Embedding Pipeline Service
        
        Args:
            multimodal_embedding_service: Service for generating multimodal embeddings
            text_embedding_service: Service for generating text embeddings
            ocr_service: Service for OCR text extraction
            milvus_service: Service for Milvus vector database operations
            chunk_size: Size of text chunks in characters
            chunk_overlap: Overlap between chunks in characters
        """
        self.multimodal_embedding_service = multimodal_embedding_service
        self.text_embedding_service = text_embedding_service
        self.ocr_service = ocr_service
        self.milvus_service = milvus_service
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
    
    @staticmethod
    def chunk_text(text: str, chunk_size: int = 200, overlap: int = 50) -> List[str]:
        """
        Split text into overlapping chunks
        
        Args:
            text: Text to chunk
            chunk_size: Size of each chunk in characters
            overlap: Number of overlapping characters between chunks
            
        Returns:
            List of text chunks
        """
        if not text or len(text.strip()) == 0:
            return []
        
        text = text.strip()
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + chunk_size
            chunk = text[start:end]
            
            if chunk.strip():
                chunks.append(chunk)
            
            start = end - overlap
            
            if end >= len(text):
                break
        
        return chunks
    
    async def process_option_a(
        self, 
        file: UploadFile, 
        collection_name: str
    ) -> EmbeddingResponse:
        """
        Option A: Direct Multimodal Embeddings
        
        1. Reads image file
        2. Converts to base64
        3. Sends to Cohere embed-v4:0 via LiteLLM proxy
        4. Stores embedding in Milvus
        
        Args:
            file: Uploaded image file
            collection_name: Target Milvus collection
            
        Returns:
            EmbeddingResponse with success status and metadata
        """
        image_content = await file.read()
        logger.info(f"Processing Option A - Multimodal Embedding ({len(image_content)} bytes)")
        
        # Validate image
        try:
            image = Image.open(BytesIO(image_content))
            logger.info(f"Image format: {image.format}, size: {image.size}, mode: {image.mode}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {str(e)}")
        
        # Convert to base64
        base64_image = base64.b64encode(image_content).decode('utf-8')
        
        # Generate multimodal embedding
        logger.info("Generating multimodal embedding...")
        embedding = self.multimodal_embedding_service.generate_image_embedding(base64_image)
        
        if not embedding:
            raise HTTPException(status_code=500, detail="Failed to generate embedding")
        
        logger.info(f"Generated embedding with dimension: {len(embedding)}")
        
        # Store in Milvus
        entity = {
            "vector": embedding,
            "image_name": file.filename,
            "content_type": file.content_type
        }
        
        self.milvus_service.insert(collection_name, [entity])
        logger.info(f"Stored embedding in Milvus collection: {collection_name}")
        
        return EmbeddingResponse(
            embedding_dimension=len(embedding),
            image_name=file.filename,
            success=True,
            message=f"Successfully embedded and stored image using Option A in {collection_name}",
            option_used="A"
        )
    
    async def process_option_b(
        self, 
        file: UploadFile, 
        collection_name: str
    ) -> EmbeddingResponse:
        """
        Option B: OCR + Text Embeddings with Chunking
        
        1. Reads image file
        2. Extracts text using Tesseract OCR
        3. Chunks the extracted text
        4. Embeds each chunk using Cohere embed-multilingual-v3
        5. Stores chunk embeddings in Milvus
        
        Args:
            file: Uploaded image file
            collection_name: Target Milvus collection
            
        Returns:
            EmbeddingResponse with success status and metadata
        """
        image_content = await file.read()
        logger.info(f"Processing Option B - OCR + Text Embedding ({len(image_content)} bytes)")
        
        # Validate image
        try:
            image = Image.open(BytesIO(image_content))
            logger.info(f"Image format: {image.format}, size: {image.size}, mode: {image.mode}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {str(e)}")
        
        # Extract text using OCR
        logger.info("Extracting text via OCR...")
        try:
            extracted_text = self.ocr_service.extract_text_from_bytes(image_content)
            
            if not extracted_text or len(extracted_text.strip()) == 0:
                logger.warning("No text extracted from image")
                return EmbeddingResponse(
                    image_name=file.filename,
                    success=False,
                    message="No text found in the image using OCR",
                    option_used="B"
                )
            
            logger.info(f"Extracted text ({len(extracted_text)} characters): {extracted_text[:100]}...")
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"OCR extraction failed: {str(e)}")
        
        # Chunk the extracted text
        logger.info(f"Chunking text (chunk_size={self.chunk_size}, overlap={self.chunk_overlap})...")
        text_chunks = self.chunk_text(extracted_text, self.chunk_size, self.chunk_overlap)
        
        if not text_chunks:
            logger.warning("No valid chunks created from extracted text")
            return EmbeddingResponse(
                image_name=file.filename,
                success=False,
                message="Failed to create chunks from extracted text",
                option_used="B"
            )
        
        logger.info(f"Created {len(text_chunks)} chunks from extracted text")
        
        # Generate embeddings for each chunk
        logger.info("Generating embeddings for text chunks...")
        entities = []
        
        try:
            for chunk_idx, chunk in enumerate(text_chunks):
                # Generate embedding for this chunk
                chunk_embedding = self.text_embedding_service.generate_embedding(chunk)
                
                if not chunk_embedding:
                    logger.warning(f"Failed to generate embedding for chunk {chunk_idx}")
                    continue
                
                # Create entity with chunk metadata
                entity = {
                    "vector": chunk_embedding,
                    "image_name": file.filename,
                    "content_type": file.content_type,
                    "extracted_text": chunk,
                    "chunk_index": chunk_idx,
                    "total_chunks": len(text_chunks)
                }
                entities.append(entity)
                
                logger.debug(f"Generated embedding for chunk {chunk_idx + 1}/{len(text_chunks)} (dim={len(chunk_embedding)})")
            
            if not entities:
                raise HTTPException(status_code=500, detail="Failed to generate embeddings for any chunks")
            
            logger.info(f"Generated embeddings for {len(entities)} chunks")
            
        except Exception as e:
            logger.error(f"Text embedding generation failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Text embedding failed: {str(e)}")
        
        # Store all chunk embeddings in Milvus
        self.milvus_service.insert(collection_name, entities)
        logger.info(f"Stored {len(entities)} chunk embeddings in Milvus collection: {collection_name}")
        
        return EmbeddingResponse(
            embedding_dimension=len(entities[0]["vector"]) if entities else None,
            image_name=file.filename,
            success=True,
            message=f"Successfully extracted text via OCR, created {len(entities)} chunks, and stored embeddings in {collection_name}",
            option_used="B",
            extracted_text=extracted_text,
            chunk_count=len(entities)
        )
    
    async def process_option_c(
        self, 
        file: UploadFile, 
        collection_name: str
    ) -> EmbeddingResponse:
        """
        Option C: Hybrid Strategy with Dual-Vector Storage
        
        1. Reads image file
        2. Generates multimodal embedding using Cohere embed-v4:0 (Option A approach)
        3. Extracts text using Tesseract OCR (Option B approach)
        4. Generates text embedding using Cohere embed-multilingual-v3
        5. Stores BOTH embeddings as separate vector fields in Milvus
        6. Enables hybrid search with weighted combination during retrieval
        
        Args:
            file: Uploaded image file
            collection_name: Target Milvus collection
            
        Returns:
            EmbeddingResponse with success status and metadata
        """
        # Read image file
        image_content = await file.read()
        logger.info(f"Processing Option C - Hybrid Strategy ({len(image_content)} bytes)")
        
        # Validate image
        try:
            image = Image.open(BytesIO(image_content))
            logger.info(f"Image format: {image.format}, size: {image.size}, mode: {image.mode}")
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image file: {str(e)}")
        
        # Step 1: Generate multimodal embedding (like Option A)
        base64_image = base64.b64encode(image_content).decode('utf-8')
        logger.info("Generating multimodal embedding...")
        multimodal_embedding = self.multimodal_embedding_service.generate_image_embedding(base64_image)
        
        if not multimodal_embedding:
            raise HTTPException(status_code=500, detail="Failed to generate multimodal embedding")
        
        logger.info(f"Generated multimodal embedding with dimension: {len(multimodal_embedding)}")
        
        # Step 2: Extract text via OCR (like Option B)
        logger.info("Extracting text via OCR...")
        try:
            extracted_text = self.ocr_service.extract_text_from_bytes(image_content)
            
            if not extracted_text or len(extracted_text.strip()) == 0:
                logger.warning("No text extracted from image, using empty string for text embedding")
                extracted_text = ""
            else:
                logger.info(f"Extracted text ({len(extracted_text)} characters): {extracted_text[:100]}...")
            
        except Exception as e:
            logger.error(f"OCR extraction failed: {e}", exc_info=True)
            # For hybrid approach, OCR failure is not fatal - we still have multimodal embedding
            logger.warning("Continuing with empty text due to OCR failure")
            extracted_text = ""
        
        # Step 3: Generate text embedding
        logger.info("Generating text embedding...")
        try:
            # Use empty string if no text was extracted
            text_for_embedding = extracted_text if extracted_text else " "
            text_embedding = self.text_embedding_service.generate_embedding(text_for_embedding)
            
            if not text_embedding:
                raise HTTPException(status_code=500, detail="Failed to generate text embedding")
            
            logger.info(f"Generated text embedding with dimension: {len(text_embedding)}")
            
        except Exception as e:
            logger.error(f"Text embedding generation failed: {e}", exc_info=True)
            raise HTTPException(status_code=500, detail=f"Text embedding failed: {str(e)}")
        
        # Step 4: Store both embeddings in Milvus as separate vector fields
        entity = {
            "multimodal_vector": multimodal_embedding,  # 1536 dims
            "text_vector": text_embedding,              # 1024 dims
            "image_name": file.filename,
            "content_type": file.content_type,
            "extracted_text": extracted_text
        }
        
        self.milvus_service.insert(collection_name, [entity])
        logger.info(f"Stored dual-vector embeddings in Milvus collection: {collection_name}")
        
        return EmbeddingResponse(
            embedding_dimension=len(multimodal_embedding) + len(text_embedding),  # Combined dims
            image_name=file.filename,
            success=True,
            message=f"Successfully stored hybrid embeddings (multimodal:{len(multimodal_embedding)}d + text:{len(text_embedding)}d) in {collection_name}",
            option_used="C",
            extracted_text=extracted_text
        )
