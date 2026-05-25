"""
Repository for tenant configuration database operations
"""

import logging
from typing import Optional
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session
from src.reinvention_ai_enterprise_memory.config.database import SessionLocal, TenantConfigTable
from src.reinvention_ai_enterprise_memory.models.tenant_config import TenantConfig

logger = logging.getLogger(__name__)


class TenantConfigRepository:
    """Repository for tenant configuration operations"""

    def __init__(self):
        self.db: Session = SessionLocal()

    def _safe_rollback(self) -> None:
        """Rollback current transaction if session is in failed state."""
        try:
            self.db.rollback()
        except Exception:
            logger.debug("Session rollback failed while recovering from DB error", exc_info=True)

    def _get_generate_presigned_url_flag(self, tenant_id: str, classification_context: str) -> bool:
        """
        Dynamically check if generate_presigned_url column exists and get its value.
        Returns False if column doesn't exist or value is False/NULL.
        """
        try:
            result = self.db.execute(
                text("""
                    SELECT generate_presigned_url 
                    FROM em_tenant_configs 
                    WHERE tenant_id = :tenant_id 
                    AND LOWER(classification_context) = LOWER(:classification_context)
                """),
                {"tenant_id": tenant_id, "classification_context": classification_context}
            ).fetchone()
            return bool(result[0]) if result and result[0] is not None else False
        except (OperationalError, ProgrammingError) as e:
            self._safe_rollback()
            logger.debug("Column 'generate_presigned_url' may not exist or DB returned an operational/programming error; defaulting to False", exc_info=True)
            return False
        except Exception as e:
            self._safe_rollback()
            logger.error("Unexpected error while fetching 'generate_presigned_url' flag", exc_info=True)
            return False
    
    def _get_presigned_url_expiry_minutes(self, tenant_id: str, classification_context: str) -> int:
        """
        Dynamically check if presigned_url_expiry_minutes column exists and get its value.
        Returns 1440 (24 hours) if column doesn't exist or value is NULL.
        """
        try:
            result = self.db.execute(
                text("""
                    SELECT presigned_url_expiry_minutes
                    FROM em_tenant_configs 
                    WHERE tenant_id = :tenant_id 
                    AND LOWER(classification_context) = LOWER(:classification_context)
                """),
                {"tenant_id": tenant_id, "classification_context": classification_context}
            ).fetchone()
            return int(result[0]) if result and result[0] is not None else 1440
        except (OperationalError, ProgrammingError) as e:
            self._safe_rollback()
            logger.debug("Column 'presigned_url_expiry_minutes' may not exist or DB returned an operational/programming error; defaulting to 1440", exc_info=True)
            return 1440
        except Exception as e:
            self._safe_rollback()
            logger.error(
                "Unexpected error while fetching 'presigned_url_expiry_minutes'", exc_info=True
            )
            return 1440
    
    def get_tenant_config(self, tenant_id: str, classification_context: str) -> Optional[TenantConfig]:
        """
        Get tenant configuration by tenant ID and classification context

        Args:
            tenant_id: Tenant identifier
            classification_context: Classification context (sop, rfp, etc.)
            
        Returns:
            TenantConfig if found, None otherwise
        """
        try:
            tenant_record = self.db.query(TenantConfigTable).filter(
                TenantConfigTable.tenant_id == tenant_id,
                TenantConfigTable.classification_context == classification_context,
                TenantConfigTable.is_active == True
            ).first()
            
            if not tenant_record:
                logger.warning(f"Tenant configuration not found for tenant_id: {tenant_id}, classification_context: {classification_context}")
                return None
            
            # Convert to Pydantic model
            tenant_config = TenantConfig(
                tenant_id=tenant_record.tenant_id,
                classification_context=tenant_record.classification_context,
                tenant_name=tenant_record.tenant_name,
                region=tenant_record.region,
                model_name=tenant_record.model_name,
                embedding_model_id=tenant_record.embedding_model_id,
                litellm_mode=getattr(tenant_record, "litellm_mode", "proxy"),
                litellm_api_key=getattr(tenant_record, "litellm_api_key", None),
                litellm_proxy_url=getattr(tenant_record, "litellm_proxy_url", None),
                litellm_team_id=getattr(tenant_record, "litellm_team_id", None),
                litellm_team_key=getattr(tenant_record, "litellm_team_key", None),
                embedding_batch_size=getattr(tenant_record, "embedding_batch_size", 128),
                embedding_max_text_chars=getattr(tenant_record, "embedding_max_text_chars", 20000),
                embedding_request_connect_timeout=getattr(
                    tenant_record, "embedding_request_connect_timeout", 10
                ),
                embedding_request_read_timeout=getattr(
                    tenant_record, "embedding_request_read_timeout", 120
                ),
                embedding_request_timeout_retries=getattr(
                    tenant_record, "embedding_request_timeout_retries", 2
                ),
                litellm_llm_request_timeout=getattr(
                    tenant_record, "litellm_llm_request_timeout", 60
                ),
                chunking_strategy=getattr(tenant_record, "chunking_strategy", "recursive"),
                max_chunk_size=getattr(tenant_record, "max_chunk_size", 2000),
                chunk_overlap=getattr(tenant_record, "chunk_overlap", 200),
                paragraphs_per_chunk=getattr(tenant_record, "paragraphs_per_chunk", 5),
                sentences_per_chunk=getattr(tenant_record, "sentences_per_chunk", 10),
                min_chunk_size=getattr(tenant_record, "min_chunk_size", 100),
                similarity_threshold=getattr(tenant_record, "similarity_threshold", 0.3),
                topic_modeling_strategy=getattr(
                    tenant_record, "topic_modeling_strategy", "bertopic"
                ),
                n_topics=getattr(tenant_record, "n_topics", 10),
                min_cluster_size=getattr(tenant_record, "min_cluster_size", 5),
                document_parser=getattr(tenant_record, "document_parser", "fitz"),
                vector_store_type=getattr(tenant_record, "vector_store_type", "postgres"),
                retrieval_method=getattr(tenant_record, "retrieval_method", "semantic"),
                retrieval_multiplication_factor=getattr(
                    tenant_record, "retrieval_multiplication_factor", 1.0
                ),
                rerank_chunks=getattr(tenant_record, "rerank_chunks", False),
                retrieval_max_ingestion_ids=getattr(
                    tenant_record, "retrieval_max_ingestion_ids", 5
                ),
                generate_presigned_url=self._get_generate_presigned_url_flag(
                    tenant_id, classification_context
                ),
                presigned_url_expiry_minutes=self._get_presigned_url_expiry_minutes(
                    tenant_id, classification_context
                ),
                is_active=getattr(tenant_record, "is_active", True),
            )

            return tenant_config

        except Exception as e:
            self._safe_rollback()
            logger.error(f"Error getting tenant config: {e!s}", exc_info=True)
            return None

    def create_tenant_config(self, tenant_config: TenantConfig) -> bool:
        """
        Create a new tenant configuration

        Args:
            tenant_config: TenantConfig object

        Returns:
            True if successful, False otherwise
        """
        try:
            tenant_record = TenantConfigTable(
                tenant_id=tenant_config.tenant_id,
                classification_context=tenant_config.classification_context,
                tenant_name=tenant_config.tenant_name,
                region=tenant_config.region,
                model_name=tenant_config.model_name,
                embedding_model_id=tenant_config.embedding_model_id,
                litellm_mode=getattr(tenant_config, "litellm_mode", "proxy"),
                litellm_api_key=getattr(tenant_config, "litellm_api_key", None),
                litellm_proxy_url=getattr(tenant_config, "litellm_proxy_url", None),
                litellm_team_id=getattr(tenant_config, "litellm_team_id", None),
                litellm_team_key=getattr(tenant_config, "litellm_team_key", None),
                embedding_batch_size=getattr(tenant_config, "embedding_batch_size", 128),
                embedding_max_text_chars=getattr(tenant_config, "embedding_max_text_chars", 20000),
                embedding_request_connect_timeout=getattr(
                    tenant_config, "embedding_request_connect_timeout", 10
                ),
                embedding_request_read_timeout=getattr(
                    tenant_config, "embedding_request_read_timeout", 120
                ),
                embedding_request_timeout_retries=getattr(
                    tenant_config, "embedding_request_timeout_retries", 2
                ),
                litellm_llm_request_timeout=getattr(
                    tenant_config, "litellm_llm_request_timeout", 60
                ),
                chunking_strategy=getattr(tenant_config, "chunking_strategy", "recursive"),
                max_chunk_size=getattr(tenant_config, "max_chunk_size", 2000),
                chunk_overlap=getattr(tenant_config, "chunk_overlap", 200),
                paragraphs_per_chunk=getattr(tenant_config, "paragraphs_per_chunk", 5),
                sentences_per_chunk=getattr(tenant_config, "sentences_per_chunk", 10),
                min_chunk_size=getattr(tenant_config, "min_chunk_size", 100),
                similarity_threshold=getattr(tenant_config, "similarity_threshold", 0.3),
                topic_modeling_strategy=getattr(
                    tenant_config, "topic_modeling_strategy", "bertopic"
                ),
                n_topics=getattr(tenant_config, "n_topics", 10),
                min_cluster_size=getattr(tenant_config, "min_cluster_size", 5),
                document_parser=getattr(tenant_config, "document_parser", "fitz"),
                vector_store_type=getattr(tenant_config, "vector_store_type", "postgres"),
                retrieval_method=getattr(tenant_config, "retrieval_method", "semantic"),
                retrieval_multiplication_factor=getattr(
                    tenant_config, "retrieval_multiplication_factor", 1.0
                ),
                rerank_chunks=getattr(tenant_config, "rerank_chunks", False),
                retrieval_max_ingestion_ids=getattr(
                    tenant_config, "retrieval_max_ingestion_ids", 5
                ),
                is_active=getattr(tenant_config, "is_active", True),
            )

            self.db.add(tenant_record)
            self.db.commit()

            logger.info(f"Tenant configuration created for tenant_id: {tenant_config.tenant_id}")
            return True

        except Exception as e:
            logger.error(f"Error creating tenant config: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    def update_tenant_config(self, tenant_id: str, tenant_config: TenantConfig) -> bool:
        """
        Update an existing tenant configuration

        Args:
            tenant_id: Tenant identifier
            tenant_config: TenantConfig object with updated values

        Returns:
            True if successful, False otherwise
        """
        try:
            tenant_record = (
                self.db.query(TenantConfigTable)
                .filter(
                    TenantConfigTable.tenant_id == tenant_id,
                    TenantConfigTable.classification_context
                    == tenant_config.classification_context,
                )
                .first()
            )

            if not tenant_record:
                logger.warning(f"Tenant configuration not found for update: {tenant_id}")
                return False

            # Update fields
            tenant_record.tenant_name = tenant_config.tenant_name
            tenant_record.region = tenant_config.region
            tenant_record.model_name = tenant_config.model_name
            tenant_record.embedding_model_id = tenant_config.embedding_model_id
            tenant_record.litellm_mode = tenant_config.litellm_mode
            tenant_record.litellm_api_key = tenant_config.litellm_api_key
            tenant_record.litellm_proxy_url = tenant_config.litellm_proxy_url
            tenant_record.litellm_team_id = tenant_config.litellm_team_id
            tenant_record.litellm_team_key = tenant_config.litellm_team_key
            tenant_record.embedding_batch_size = tenant_config.embedding_batch_size
            tenant_record.embedding_max_text_chars = tenant_config.embedding_max_text_chars
            tenant_record.embedding_request_connect_timeout = (
                tenant_config.embedding_request_connect_timeout
            )
            tenant_record.embedding_request_read_timeout = (
                tenant_config.embedding_request_read_timeout
            )
            tenant_record.embedding_request_timeout_retries = (
                tenant_config.embedding_request_timeout_retries
            )
            tenant_record.litellm_llm_request_timeout = tenant_config.litellm_llm_request_timeout
            tenant_record.chunking_strategy = tenant_config.chunking_strategy
            tenant_record.max_chunk_size = tenant_config.max_chunk_size
            tenant_record.chunk_overlap = tenant_config.chunk_overlap
            tenant_record.paragraphs_per_chunk = tenant_config.paragraphs_per_chunk
            tenant_record.sentences_per_chunk = tenant_config.sentences_per_chunk
            tenant_record.min_chunk_size = tenant_config.min_chunk_size
            tenant_record.topic_modeling_strategy = tenant_config.topic_modeling_strategy
            tenant_record.n_topics = tenant_config.n_topics
            tenant_record.min_cluster_size = tenant_config.min_cluster_size
            tenant_record.document_parser = tenant_config.document_parser
            tenant_record.vector_store_type = tenant_config.vector_store_type
            tenant_record.retrieval_method = tenant_config.retrieval_method
            tenant_record.retrieval_multiplication_factor = getattr(
                tenant_config, "retrieval_multiplication_factor", 1.0
            )
            tenant_record.rerank_chunks = tenant_config.rerank_chunks
            tenant_record.retrieval_max_ingestion_ids = getattr(
                tenant_config, "retrieval_max_ingestion_ids", 5
            )
            tenant_record.is_active = tenant_config.is_active

            self.db.commit()
            logger.info(f"Tenant configuration updated for tenant_id: {tenant_id}")
            return True

        except Exception as e:
            logger.error(f"Error updating tenant config: {e!s}", exc_info=True)
            self.db.rollback()
            return False

    def close(self):
        """Close database session"""
        self.db.close()
