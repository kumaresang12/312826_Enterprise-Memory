from pydantic import BaseModel
from typing import List, Optional

# Pydantic models
class ImageSearchRequest(BaseModel):
    """Request model for image search"""
    collection_name: str = "multimodal_images"
    top_k: int = 5

class ImageSearchResponse(BaseModel):
    """Response model for image search"""
    results: List[dict]
    total_found: int

class EmbeddingResponse(BaseModel):
    """Response model for embedding generation"""
    embedding_dimension: Optional[int] = None
    image_name: str
    success: bool
    message: str
    option_used: str
    extracted_text: Optional[str] = None  # For OCR (Option B)
    chunk_count: Optional[int] = None  # For Option B chunking

class TextRetrievalRequest(BaseModel):
    """Request model for text-based retrieval (Option B)"""
    query_text: str
    top_k: int = 5

class RetrievalResponse(BaseModel):
    """Response model for retrieval"""
    option_used: str
    message: str
    results: Optional[List[dict]] = None