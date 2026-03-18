"""
Configuration constants for the spike application
"""

from enum import Enum


# Collection name mapping for each option
OPTION_COLLECTION_MAP = {
    "A": "multimodal_images",
    "B": "ocr_text_embeddings",
    "C": "hybrid_embedding"
}

# Embedding dimensions for each collection
COLLECTION_DIMENSIONS = {
    "multimodal_images": 1536,  
    "ocr_text_embeddings": 1024,  
    "hybrid_embedding": {  
        "multimodal_vector": 1536,  
        "text_vector": 1024  
    }
}

# Collections that need extracted_text field
COLLECTIONS_WITH_TEXT_FIELD = ["ocr_text_embeddings", "hybrid_embedding"]


CHUNK_SIZE = 200  
CHUNK_OVERLAP = 50 

# Enums
class EmbeddingOption(str, Enum):
    """Embedding approach options"""
    A = "A"  
    B = "B"  
    C = "C"  