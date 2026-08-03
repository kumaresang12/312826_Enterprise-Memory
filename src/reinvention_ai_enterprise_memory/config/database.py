"""
Database configuration - RDS Connection Management Only
Tables are manually created in Amazon RDS (POC mode)
"""

import os
from sqlalchemy import create_engine, Column, Index, String, Integer, Boolean, DateTime, Float, ForeignKeyConstraint, text, MetaData
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
import logging
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logger = logging.getLogger(__name__)

# Database URL from environment variable
# Note: Using 'agais' database in AWS RDS
DATABASE_URL = os.getenv(
    "DATABASE_URL"
)

# Force all ORM and unqualified SQL operations to target this schema.
APP_DB_SCHEMA = (os.getenv("DB_SCHEMA") or "enterprisememory").strip()

# Create SQLAlchemy engine with increased pool size for production
# AWS RDS connections can be slow, so we increase pool and add recycling
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,  # Verify connections before using them
    echo=False,
    pool_size=20,  # Increased from default 5 to handle more concurrent requests
    max_overflow=30,  # Increased from default 10 for burst capacity
    pool_timeout=60,  # Increased from default 30 seconds
    pool_recycle=3600,  # Recycle connections every hour (AWS RDS best practice)
    connect_args={
        "connect_timeout": 10,  # Connection timeout in seconds
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 5,
        "options": f"-csearch_path={APP_DB_SCHEMA}",
    }
)

# Create session maker
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Base class for models
Base = declarative_base(metadata=MetaData(schema=APP_DB_SCHEMA))


def get_table_name(tenant_id: str, classification_context: str, language: str, table_type: str = "ingestions") -> str:
    """
    Generate dynamic table name based on tenant, classification context, and language
    
    Args:
        tenant_id: Tenant identifier (e.g., 'EMtenant1' or UUID)
        classification_context: Classification context (e.g., 'SOP')
        language: Language code (e.g., 'EN')
        table_type: Either 'ingestions' or 'chunks'
    
    Returns:
        Table name (e.g., 'EMtenant1_SOP_EN_Ingestions')
    """
    # If tenant_id starts with number, prefix with underscore to make valid table name
    safe_tenant_id = tenant_id if tenant_id[0].isalpha() else f"_{tenant_id}"
    
    if table_type == "chunks":
        return f"{safe_tenant_id}_{classification_context}_{language}_Ingestions_Chunks"
    return f"{safe_tenant_id}_{classification_context}_{language}_Ingestions"


class TenantConfigTable(Base):
    """Tenant configuration table - Manually created in RDS"""
    __tablename__ = "em_tenant_configs"
    __table_args__ = {"schema": APP_DB_SCHEMA}
    
    tenant_id = Column(String, primary_key=True)
    classification_context = Column(String, primary_key=True)
    tenant_name = Column(String, nullable=False)
    region = Column(String, nullable=False)
    
    # Model configuration
    model_name = Column(String, nullable=False)
    embedding_model_id = Column(String, nullable=False)
    
    # LiteLLM configuration
    litellm_mode = Column(String, default="proxy", nullable=False)
    litellm_api_key = Column(String, nullable=True)
    litellm_proxy_url = Column(String, nullable=True)
    litellm_team_id = Column(String, nullable=True)
    litellm_team_key = Column(String, nullable=True)
    embedding_batch_size = Column(Integer, default=128)
    embedding_max_text_chars = Column(Integer, default=20000)
    embedding_request_connect_timeout = Column(Integer, default=10)
    embedding_request_read_timeout = Column(Integer, default=120)
    embedding_request_timeout_retries = Column(Integer, default=2)
    litellm_llm_request_timeout = Column(Integer, default=60)
    
    # Chunking configuration
    chunking_strategy = Column(String, default="paragraph", nullable=False)
    max_chunk_size = Column(Integer, default=500)
    chunk_overlap = Column(Integer, default=50)
    paragraphs_per_chunk = Column(Integer, default=5)
    sentences_per_chunk = Column(Integer, default=10)
    min_chunk_size = Column(Integer, default=100)
    similarity_threshold = Column(Float, default=0.3)
    
    # Topic modeling configuration
    topic_modeling_strategy = Column(String, default="bertopic", nullable=False)
    n_topics = Column(Integer, default=10)
    min_cluster_size = Column(Integer, default=5)
    
    # Document parser configuration
    document_parser = Column(String, default="fitz", nullable=False)
    
    # Vector store configuration
    vector_store_type = Column(String, default="postgres", nullable=False)
    
    # Retrieval configuration
    retrieval_method = Column(String, default="semantic", nullable=False)
    retrieval_multiplication_factor = Column(Float, default=1.0, nullable=False)
    rerank_chunks = Column(Boolean, default=False, nullable=False)
    retrieval_max_ingestion_ids = Column(Integer, default=5, nullable=False)
    
    # Language configuration
    language = Column(String, default="en", nullable=False)

    # Pre-signed URL configuration
    generate_presigned_url = Column(Boolean, default=False, nullable=False)
    presigned_url_expiry_minutes = Column(Integer, default=1440, nullable=False)

    
    # Status and timestamps
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class ProjectsTable(Base):
    """
    Projects table - tracks project initialization and Milvus collection mapping.

    Security: (tenant_id, classification_context) is enforced as a composite foreign key
    referencing em_tenant_configs, preventing orphaned projects for unknown tenants/contexts.
    """
    __tablename__ = "em_projects"

    # Composite FK constraint: (tenant_id, classification_context) must exist in em_tenant_configs
    # Partial unique index: prevents duplicate active projects at the DB level, closing the race-
    # condition window that exists when relying on application-layer checks alone. The WHERE clause
    # intentionally excludes inactive projects so a project name can be reused after deactivation.
    __table_args__ = (
        ForeignKeyConstraint(
            ["tenant_id", "classification_context"],
            [
                f"{APP_DB_SCHEMA}.em_tenant_configs.tenant_id",
                f"{APP_DB_SCHEMA}.em_tenant_configs.classification_context",
            ],
            name="fk_projects_tenant",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        Index(
            "uq_projects_active_name_tenant_context_language",
            "project_name",
            "tenant_id",
            "classification_context",
            "language",
            unique=True,
            postgresql_where=text("project_status = 'ACTIVE'"),
        ),
        {"schema": APP_DB_SCHEMA},
    )

    project_id = Column(String, primary_key=True, nullable=False)
    tenant_id = Column(String, nullable=False, index=True)
    project_name = Column(String, nullable=False)
    description = Column(String, nullable=True)
    classification_context = Column(String, nullable=False)
    language = Column(String, nullable=False, default="EN")
    milvus_collection_name = Column(String, unique=True, nullable=False)
    embedding_dimension = Column(Integer, nullable=False, default=1024)
    project_status = Column(String, nullable=False, default="ACTIVE")
    purged_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)


def get_db():
    """Get database session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
