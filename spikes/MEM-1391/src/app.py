"""
Spike: Multimodal Image Embedding with Cohere embed-v4:0
Option A - Direct Multimodal Embeddings

This spike demonstrates:
1. Feeding images directly into multimodal embedding model (Cohere embed-v4:0)
2. Storing image embeddings in Milvus vector database
3. Performing similarity search on images
"""

import os
import logging
from typing import Optional
from fastapi import FastAPI, UploadFile, File, HTTPException, Form
from fastapi.middleware.cors import CORSMiddleware

from src.schema.models import (
    ImageSearchRequest,
    ImageSearchResponse,
    EmbeddingResponse,
    TextRetrievalRequest,
    RetrievalResponse
)
from src.services.multimodal_embedding_service import MultimodalEmbeddingService
from src.services.milvus_service import MilvusService
from src.services.ocr_service import OCRService
from src.services.text_embedding_service import TextEmbeddingService
from src.services.embedding_pipeline_service import EmbeddingPipelineService
from src.services.retrieval_service import RetrievalService
from src.configuration.config import (
    OPTION_COLLECTION_MAP,
    COLLECTION_DIMENSIONS,
    COLLECTIONS_WITH_TEXT_FIELD,
    CHUNK_SIZE,
    CHUNK_OVERLAP,
    EmbeddingOption
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)



app = FastAPI(
    title="Spike: Multimodal Image Embedding",
    description="Testing Option A - Direct Multimodal Embeddings using Cohere embed-v4:0",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize services
embedding_service = None
milvus_service = None
ocr_service = None
text_embedding_service = None
embedding_pipeline_service = None
retrieval_service = None

@app.on_event("startup")
async def startup_event():
    """Initialize services on startup"""
    global embedding_service, milvus_service, ocr_service, text_embedding_service, embedding_pipeline_service, retrieval_service
    
    logger.info("Starting Spike: Multimodal Image Embedding System...")
    
    
    litellm_url = os.getenv("LITELLM_PROXY_URL", "http://litellm:4000")
    litellm_key = os.getenv("LITELLM_API_KEY", "litellm-spike-key-2026")
    model = os.getenv("LITELLM_MULTIMODAL_MODEL", "cohere.embed-v4:0")
    
    embedding_service = MultimodalEmbeddingService(
        proxy_url=litellm_url,
        api_key=litellm_key,
        model=model
    )
    logger.info(f"Initialized MultimodalEmbeddingService with model: {model}")
    
    
    ocr_service = OCRService(
        tesseract_cmd=None, 
        lang="eng"
    )
    logger.info("Initialized OCRService")
    
    
    text_model = os.getenv("LITELLM_TEXT_MODEL", "cohere.embed-multilingual-v3")
    text_embedding_service = TextEmbeddingService(
        proxy_url=litellm_url,
        api_key=litellm_key,
        model=text_model
    )
    logger.info(f"Initialized TextEmbeddingService with model: {text_model}")
    
    milvus_url = os.getenv("MILVUS_URL", "http://milvus:19530")
    milvus_token = os.getenv("MILVUS_TOKEN", "milvus-spike-token-2026")
    
    milvus_service = MilvusService(
        uri=milvus_url,
        token=milvus_token
    )
    logger.info(f"Initialized MilvusService at: {milvus_url}")
    
    # Initialize Embedding Pipeline Service
    embedding_pipeline_service = EmbeddingPipelineService(
        multimodal_embedding_service=embedding_service,
        text_embedding_service=text_embedding_service,
        ocr_service=ocr_service,
        milvus_service=milvus_service,
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )
    logger.info("✓ Initialized EmbeddingPipelineService")
    
    # Initialize Retrieval Service
    retrieval_service = RetrievalService(
        multimodal_embedding_service=embedding_service,
        text_embedding_service=text_embedding_service,
        milvus_service=milvus_service
    )
    logger.info("✓ Initialized RetrievalService")
    
    logger.info("✓ Services initialized. Collections will be created on-demand.")


@app.get("/")
async def root():
    """Health check endpoint"""
    current_model = os.getenv("LITELLM_MULTIMODAL_MODEL", "cohere.embed-v4:0")
    text_model = os.getenv("LITELLM_TEXT_MODEL", "cohere.embed-multilingual-v3")
    return {
        "service": "Spike: Multimodal Image Embedding",
        "status": "healthy",
        "version": "1.0.0",
        "options": {
            "A": "Direct Multimodal Embeddings (Cohere embed-v4:0)",
            "B": "OCR + Text Embeddings with Chunking (Tesseract + Cohere multilingual)",
            "C": "Hybrid Strategy - Dual-Vector Storage (Multimodal + Text embeddings)"
        },
        "models": {
            "multimodal": current_model,
            "text": text_model
        },
        "vector_db": "Milvus v2.6.9",
        "collections": {
            "multimodal_images": "1536 dim (Option A)",
            "ocr_text_embeddings": "1024 dim with chunking (Option B)",
            "hybrid_embedding": "Dual-vector: 1536d + 1024d (Option C)"
        },
        "features": {
            "option_a": "Image → Multimodal Embedding → Vector Search",
            "option_b": "Image → OCR → Text Chunks → Text Embeddings → Vector Search",
            "option_c": "Image → Multimodal + Text Embeddings → Hybrid Search with Weighted Ranking"
        }
    }


@app.post("/embed-image", response_model=EmbeddingResponse)
async def embed_image(
    file: UploadFile = File(..., description="Image file to embed"),
    option: EmbeddingOption = Form(EmbeddingOption.A, description="Select embedding approach")
):
    """
    Embed a single image using different approaches based on option selected
    
    Options:
    - A: Direct Multimodal Embeddings (Cohere embed-v4:0) → multimodal_images
    - B: OCR + Text Embeddings (Tesseract OCR + Cohere embed-multilingual-v3) → ocr_text_embeddings
    - C: Placeholder for future approach → hybrid_embedding
    
    Collection is automatically selected based on option.
    """
    try:
        collection_name = OPTION_COLLECTION_MAP[option.value]
        logger.info(f"Processing image with Option {option.value}: {file.filename} → {collection_name}")
        
        await _ensure_collection_exists(collection_name)
        
        # Route to appropriate pipeline based on option
        if option == EmbeddingOption.A:
            return await embedding_pipeline_service.process_option_a(file, collection_name)
        elif option == EmbeddingOption.B:
            return await embedding_pipeline_service.process_option_b(file, collection_name)
        elif option == EmbeddingOption.C:
            return await embedding_pipeline_service.process_option_c(file, collection_name)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error embedding image: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


async def _ensure_collection_exists(collection_name: str):
    """
    Ensure a collection exists in Milvus, create if it doesn't
    
    Args:
        collection_name: Name of the collection to check/create
    """
    try:
        existing_collections = milvus_service.list_collections()
        
        if collection_name not in existing_collections:
            dimension = COLLECTION_DIMENSIONS.get(collection_name, 1536)
            include_text = collection_name in COLLECTIONS_WITH_TEXT_FIELD
            
            milvus_service.create_collection(
                collection_name, 
                dim=dimension,
                include_text_field=include_text
            )
            logger.info(f"Created new collection: {collection_name} (dim={dimension}, text_field={include_text})")
        else:
            logger.debug(f"Collection already exists: {collection_name}")
    except Exception as e:
        logger.error(f"Error ensuring collection exists: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to create/verify collection: {str(e)}")


@app.post("/retrieve", response_model=RetrievalResponse)
async def retrieve(
    option: EmbeddingOption = Form(..., description="Select retrieval approach"),
    file: Optional[UploadFile] = File(None, description="Query image file (for Option A)"),
    query_text: Optional[str] = Form(None, description="Query text (for Option B)"),
    top_k: int = Form(5, description="Number of results to return")
):
    """
    Retrieve/search using different approaches based on option selected
    
    Options:
    - A: Multimodal image-based retrieval (Cohere embed-v4:0) → searches multimodal_images
    - B: Text-based retrieval (Cohere embed-multilingual-v3) → searches ocr_text_embeddings
    - C: Placeholder for future approach → searches hybrid_embedding
    
    Collection is automatically selected based on option.
    For Option A, provide an image file.
    For Option B, provide query text.
    For Option C, provide image file, query text, or both.
    """
    try:
        collection_name = OPTION_COLLECTION_MAP[option.value]
        logger.info(f"Retrieval request with Option {option.value} → {collection_name} (top_k={top_k})")
        
        if option == EmbeddingOption.A and not file:
            raise HTTPException(status_code=400, detail="Option A requires an image file")
        if option == EmbeddingOption.B and not query_text:
            raise HTTPException(status_code=400, detail="Option B requires query text")
        if option == EmbeddingOption.C and not file and not query_text:
            raise HTTPException(status_code=400, detail="Option C requires at least an image file or query text")
        
        # Ensure collection exists
        await _ensure_collection_exists(collection_name)
        
        # Route to appropriate retrieval pipeline based on option
        if option == EmbeddingOption.A:
            return await retrieval_service.retrieve_option_a(file, collection_name, top_k)
        elif option == EmbeddingOption.B:
            return await retrieval_service.retrieve_option_b(query_text, collection_name, top_k)
        elif option == EmbeddingOption.C:
            return await retrieval_service.retrieve_option_c(file, query_text, collection_name, top_k)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in retrieval: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
