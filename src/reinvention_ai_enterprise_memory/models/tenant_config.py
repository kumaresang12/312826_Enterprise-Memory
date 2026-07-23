"""
Tenant configuration model
"""

from pydantic import BaseModel, Field
from typing import Optional


class TenantConfig(BaseModel):
    """Tenant configuration model"""
    tenant_id: str = Field(..., description="Unique tenant identifier")
    classification_context: str = Field(..., description="Classification context (sop, rfp, policy, etc.)")
    tenant_name: str = Field(..., description="Tenant name")
    region: str = Field(..., description="Region")
    
    # Model configuration
    model_name: str = Field(..., description="Model name for processing")
    embedding_model_id: str = Field(..., description="Embedding model identifier")
    
    # LiteLLM configuration
    litellm_mode: str = Field(default="proxy", description="LiteLLM mode (proxy/sdk)")
    litellm_api_key: Optional[str] = Field(None, description="API key for LiteLLM")
    litellm_api_key_secret_ref: Optional[str] = Field(
        None,
        description="External secret reference for LiteLLM API key",
    )
    litellm_proxy_url: Optional[str] = Field(None, description="LiteLLM proxy URL")
    litellm_team_id: Optional[str] = Field(None, description="LiteLLM team ID for tenant isolation")
    litellm_team_id_secret_ref: Optional[str] = Field(
        None,
        description="External secret reference for LiteLLM team ID",
    )
    litellm_team_key: Optional[str] = Field(None, description="LiteLLM team API key for model access")
    litellm_team_key_secret_ref: Optional[str] = Field(
        None,
        description="External secret reference for LiteLLM team key",
    )
    embedding_batch_size: Optional[int] = Field(default=128, description="Embedding request batch size")
    embedding_max_text_chars: Optional[int] = Field(default=20000, description="Max characters per text before embedding")
    embedding_request_connect_timeout: Optional[int] = Field(default=10, description="Embedding connect timeout (seconds)")
    embedding_request_read_timeout: Optional[int] = Field(default=120, description="Embedding read timeout (seconds)")
    embedding_request_timeout_retries: Optional[int] = Field(default=2, description="Embedding timeout retry attempts")
    litellm_llm_request_timeout: Optional[int] = Field(default=60, description="LLM completion timeout (seconds)")
    
    # Chunking configuration
    chunking_strategy: str = Field(default="paragraph", description="Chunking strategy (paragraph/sentence/fixed_size/meaningful/recursive/semantic/heading_aware/hierarchical/token_based)")
    max_chunk_size: Optional[int] = Field(default=500, description="Maximum chunk size")
    chunk_overlap: Optional[int] = Field(default=50, description="Chunk overlap size")
    paragraphs_per_chunk: Optional[int] = Field(default=5, description="Paragraphs per chunk")
    sentences_per_chunk: Optional[int] = Field(default=10, description="Sentences per chunk")
    min_chunk_size: Optional[int] = Field(default=100, description="Minimum chunk size")
    similarity_threshold: Optional[float] = Field(default=0.3, description="Similarity threshold for semantic chunking (0.0-1.0)")
    
    # Topic modeling configuration
    topic_modeling_strategy: str = Field(default="bertopic", description="Topic modeling strategy (bertopic/lda/kmeans/none)")
    n_topics: Optional[int] = Field(default=10, description="Number of topics (for LDA/KMeans)")
    min_cluster_size: Optional[int] = Field(default=5, description="Minimum cluster size (for BERTopic)")
    
    # Document parser configuration
    document_parser: str = Field(default="fitz", description="Document parser strategy (fitz/tesseract)")
    
    # Vector store configuration
    vector_store_type: str = Field(default="postgres", description="Vector store type (postgres/milvus)")
    
    # Retrieval configuration
    retrieval_method: str = Field(default="semantic", description="Retrieval method (hybrid/semantic)")
    retrieval_multiplication_factor: float = Field(
        default=1.0,
        description="Multiplier used to expand retrieval candidate count before reranking",
    )
    rerank_chunks: bool = Field(default=False, description="Whether to rerank retrieved chunks with LLM before answer generation")
    retrieval_max_ingestion_ids: int = Field(
        default=5,
        description="Maximum number of ingestion IDs allowed per retrieval request (tenant-specific limit)"
    )
    # Language configuration
    language: str = Field(default="en", description="Language code for tenant (e.g., en, es, fr)")
    
    # Presigned URL configuration
    generate_presigned_url: bool = Field(default=False, description="Whether to generate presigned URLs for raw documents upon ingestion")
    presigned_url_expiry_minutes: Optional[int] = Field(default=1440, description="Presigned URL expiration time in minutes (default: 1440 = 24 hours)")
    
    # Status
    is_active: bool = Field(default=True, description="Whether tenant is active")
    
    class Config:
        from_attributes = True
