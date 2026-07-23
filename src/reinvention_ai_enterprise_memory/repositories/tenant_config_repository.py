"""
Repository for tenant configuration database operations
"""

import logging
import os
from typing import Optional
from threading import Lock
from sqlalchemy import text
from sqlalchemy.orm import Session
from src.reinvention_ai_enterprise_memory.config.database import SessionLocal, TenantConfigTable
from src.reinvention_ai_enterprise_memory.models.tenant_config import TenantConfig
from src.reinvention_ai_enterprise_memory.utils.litellm_secret_store import LiteLLMSecretStore

logger = logging.getLogger(__name__)


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class TenantConfigRepository:
    """Repository for tenant configuration operations"""

    _presigned_schema_ready: bool = False
    _secret_ref_schema_ready: bool = False
    _schema_lock: Lock = Lock()

    def __init__(self):
        self.db: Session = SessionLocal()
        self.secret_store = LiteLLMSecretStore()
        if _env_bool("TENANT_CONFIG_RUNTIME_SCHEMA_SYNC", True):
            self._ensure_presigned_url_columns_once()
            self._ensure_secret_ref_columns_once()

        if not self._has_required_presigned_url_columns():
            raise RuntimeError(
                "Tenant config schema is missing required columns "
                "(generate_presigned_url, presigned_url_expiry_minutes). "
                "Run migrations/startup schema sync, or enable "
                "TENANT_CONFIG_RUNTIME_SCHEMA_SYNC=true."
            )
        if not self._has_required_secret_ref_columns():
            raise RuntimeError(
                "Tenant config schema is missing required columns "
                "(litellm_api_key_secret_ref, litellm_team_id_secret_ref, litellm_team_key_secret_ref). "
                "Run migrations/startup schema sync, or enable "
                "TENANT_CONFIG_RUNTIME_SCHEMA_SYNC=true."
            )

    def _ensure_presigned_url_columns_once(self) -> None:
        if TenantConfigRepository._presigned_schema_ready:
            return
        with TenantConfigRepository._schema_lock:
            if TenantConfigRepository._presigned_schema_ready:
                return
            if self._ensure_presigned_url_columns():
                TenantConfigRepository._presigned_schema_ready = True

    def _ensure_secret_ref_columns_once(self) -> None:
        if TenantConfigRepository._secret_ref_schema_ready:
            return
        with TenantConfigRepository._schema_lock:
            if TenantConfigRepository._secret_ref_schema_ready:
                return
            if self._ensure_secret_ref_columns():
                TenantConfigRepository._secret_ref_schema_ready = True

    def _has_required_presigned_url_columns(self) -> bool:
        """Return True when em_tenant_configs has required presigned URL columns."""
        try:
            rows = self.db.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_tenant_configs'
                      AND column_name IN ('generate_presigned_url', 'presigned_url_expiry_minutes')
                    """
                )
            ).fetchall()
            available = {row[0] for row in rows}
            return {
                "generate_presigned_url",
                "presigned_url_expiry_minutes",
            }.issubset(available)
        except Exception:
            logger.warning("Failed validating tenant config schema columns", exc_info=True)
            return False

    def _has_required_secret_ref_columns(self) -> bool:
        """Return True when em_tenant_configs has required secret reference columns."""
        try:
            rows = self.db.execute(
                text(
                    """
                    SELECT column_name
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_tenant_configs'
                      AND column_name IN ('litellm_api_key_secret_ref', 'litellm_team_id_secret_ref', 'litellm_team_key_secret_ref')
                    """
                )
            ).fetchall()
            available = {row[0] for row in rows}
            return {
                "litellm_api_key_secret_ref",
                "litellm_team_id_secret_ref",
                "litellm_team_key_secret_ref",
            }.issubset(available)
        except Exception:
            logger.warning("Failed validating tenant config secret ref columns", exc_info=True)
            return False

    def _ensure_presigned_url_columns(self) -> bool:
        """Migration-safe schema alignment for presigned URL fields."""
        try:
            self.db.execute(
                text(
                    """
                    ALTER TABLE em_tenant_configs
                    ADD COLUMN IF NOT EXISTS generate_presigned_url BOOLEAN DEFAULT FALSE;
                    """
                )
            )
            self.db.execute(
                text(
                    """
                    ALTER TABLE em_tenant_configs
                    ADD COLUMN IF NOT EXISTS presigned_url_expiry_minutes INTEGER DEFAULT 1440;
                    """
                )
            )
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            logger.warning(
                "Failed ensuring tenant config schema for presigned URL fields",
                exc_info=True,
            )
            return False

    def _ensure_secret_ref_columns(self) -> bool:
        """Migration-safe schema alignment for LiteLLM secret reference fields."""
        try:
            self.db.execute(
                text(
                    """
                    ALTER TABLE em_tenant_configs
                    ADD COLUMN IF NOT EXISTS litellm_api_key_secret_ref VARCHAR;
                    """
                )
            )
            self.db.execute(
                text(
                    """
                    ALTER TABLE em_tenant_configs
                    ADD COLUMN IF NOT EXISTS litellm_team_id_secret_ref VARCHAR;
                    """
                )
            )
            self.db.execute(
                text(
                    """
                    ALTER TABLE em_tenant_configs
                    ADD COLUMN IF NOT EXISTS litellm_team_key_secret_ref VARCHAR;
                    """
                )
            )
            self.db.commit()
            return True
        except Exception:
            self.db.rollback()
            logger.warning(
                "Failed ensuring tenant config schema for secret reference fields",
                exc_info=True,
            )
            return False

    @staticmethod
    def _build_secret_ref(tenant_id: str, classification_context: str, key_name: str) -> str:
        safe_tenant = (tenant_id or "unknown").strip().lower()
        safe_context = (classification_context or "default").strip().lower()
        return f"em/{safe_tenant}/{safe_context}/{key_name}"

    def _resolve_secret_value(self, secret_ref: str | None, fallback_plaintext: str | None) -> str | None:
        if secret_ref:
            try:
                value = self.secret_store.get_secret(secret_ref)
                if value:
                    return value
            except Exception:
                logger.warning(
                    "Failed reading LiteLLM secret (has_secret_ref=%s), falling back to legacy value",
                    bool(secret_ref),
                    exc_info=True,
                )
        return fallback_plaintext

    def _persist_litellm_secrets(
        self,
        tenant_id: str,
        classification_context: str,
        tenant_config: TenantConfig,
    ) -> tuple[str | None, str | None, str | None]:
        api_key = getattr(tenant_config, "litellm_api_key", None)
        team_id = getattr(tenant_config, "litellm_team_id", None)
        team_key = getattr(tenant_config, "litellm_team_key", None)
        api_ref = getattr(tenant_config, "litellm_api_key_secret_ref", None)
        team_id_ref = getattr(tenant_config, "litellm_team_id_secret_ref", None)
        team_ref = getattr(tenant_config, "litellm_team_key_secret_ref", None)

        if api_key:
            if not api_ref:
                api_ref = self._build_secret_ref(tenant_id, classification_context, "litellm_api_key")
            self.secret_store.set_secret(api_ref, api_key)

        if team_key:
            if not team_ref:
                team_ref = self._build_secret_ref(tenant_id, classification_context, "litellm_team_key")
            self.secret_store.set_secret(team_ref, team_key)

        if team_id:
            if not team_id_ref:
                team_id_ref = self._build_secret_ref(tenant_id, classification_context, "litellm_team_id")
            self.secret_store.set_secret(team_id_ref, team_id)

        return api_ref, team_id_ref, team_ref

    def _migrate_plaintext_secrets_if_needed(self, tenant_record) -> tuple[str | None, str | None, str | None]:
        """Move legacy plaintext keys to secret store and clear DB plaintext columns."""
        tenant_id = getattr(tenant_record, "tenant_id", "")
        classification_context = getattr(tenant_record, "classification_context", "")

        api_ref = getattr(tenant_record, "litellm_api_key_secret_ref", None)
        team_id_ref = getattr(tenant_record, "litellm_team_id_secret_ref", None)
        team_ref = getattr(tenant_record, "litellm_team_key_secret_ref", None)
        api_key_plain = getattr(tenant_record, "litellm_api_key", None)
        team_id_plain = getattr(tenant_record, "litellm_team_id", None)
        team_key_plain = getattr(tenant_record, "litellm_team_key", None)
        changed = False

        if api_key_plain:
            try:
                if not api_ref:
                    api_ref = self._build_secret_ref(
                        tenant_id, classification_context, "litellm_api_key"
                    )
                    tenant_record.litellm_api_key_secret_ref = api_ref
                self.secret_store.set_secret(api_ref, api_key_plain)
                tenant_record.litellm_api_key = None
                changed = True
            except Exception:
                logger.warning(
                    "Failed migrating plaintext litellm_api_key for tenant_id=%s, context=%s",
                    tenant_id,
                    classification_context,
                    exc_info=True,
                )

        if team_key_plain:
            try:
                if not team_ref:
                    team_ref = self._build_secret_ref(
                        tenant_id, classification_context, "litellm_team_key"
                    )
                    tenant_record.litellm_team_key_secret_ref = team_ref
                self.secret_store.set_secret(team_ref, team_key_plain)
                tenant_record.litellm_team_key = None
                changed = True
            except Exception:
                logger.warning(
                    "Failed migrating plaintext litellm_team_key for tenant_id=%s, context=%s",
                    tenant_id,
                    classification_context,
                    exc_info=True,
                )

        if team_id_plain:
            try:
                if not team_id_ref:
                    team_id_ref = self._build_secret_ref(
                        tenant_id, classification_context, "litellm_team_id"
                    )
                    tenant_record.litellm_team_id_secret_ref = team_id_ref
                self.secret_store.set_secret(team_id_ref, team_id_plain)
                tenant_record.litellm_team_id = None
                changed = True
            except Exception:
                logger.warning(
                    "Failed migrating plaintext litellm_team_id for tenant_id=%s, context=%s",
                    tenant_id,
                    classification_context,
                    exc_info=True,
                )

        if changed:
            try:
                self.db.commit()
                logger.info(
                    "Migrated plaintext LiteLLM keys to secret store for tenant_id=%s, context=%s",
                    tenant_id,
                    classification_context,
                )
            except Exception:
                self._safe_rollback()
                logger.warning(
                    "Deferred plaintext LiteLLM cleanup due to DB commit failure for tenant_id=%s, context=%s",
                    tenant_id,
                    classification_context,
                    exc_info=True,
                )

        return api_ref, team_id_ref, team_ref

    def _safe_rollback(self) -> None:
        """Rollback current transaction if session is in failed state."""
        try:
            self.db.rollback()
        except Exception:
            logger.debug("Session rollback failed while recovering from DB error", exc_info=True)

    
    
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

            api_key_ref, team_id_ref, team_key_ref = self._migrate_plaintext_secrets_if_needed(tenant_record)
            resolved_api_key = self._resolve_secret_value(
                api_key_ref,
                getattr(tenant_record, "litellm_api_key", None),
            )
            resolved_team_id = self._resolve_secret_value(
                team_id_ref,
                getattr(tenant_record, "litellm_team_id", None),
            )
            resolved_team_key = self._resolve_secret_value(
                team_key_ref,
                getattr(tenant_record, "litellm_team_key", None),
            )
            
            # Convert to Pydantic model
            tenant_config = TenantConfig(
                tenant_id=tenant_record.tenant_id,
                classification_context=tenant_record.classification_context,
                tenant_name=tenant_record.tenant_name,
                region=tenant_record.region,
                model_name=tenant_record.model_name,
                embedding_model_id=tenant_record.embedding_model_id,
                litellm_mode=getattr(tenant_record, "litellm_mode", "proxy"),
                litellm_api_key=resolved_api_key,
                litellm_api_key_secret_ref=api_key_ref,
                litellm_proxy_url=getattr(tenant_record, "litellm_proxy_url", None),
                litellm_team_id=resolved_team_id,
                litellm_team_id_secret_ref=team_id_ref,
                litellm_team_key=resolved_team_key,
                litellm_team_key_secret_ref=team_key_ref,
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
                chunking_strategy=getattr(tenant_record, "chunking_strategy", "paragraph"),
                max_chunk_size=getattr(tenant_record, "max_chunk_size", 500),
                chunk_overlap=getattr(tenant_record, "chunk_overlap", 50),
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
                language=getattr(tenant_record, "language", "en"),
                generate_presigned_url=getattr(tenant_record, "generate_presigned_url", False),
                presigned_url_expiry_minutes=getattr(
                    tenant_record, "presigned_url_expiry_minutes", 1440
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
            api_key_ref, team_id_ref, team_key_ref = self._persist_litellm_secrets(
                tenant_id=tenant_config.tenant_id,
                classification_context=tenant_config.classification_context,
                tenant_config=tenant_config,
            )

            tenant_record = TenantConfigTable(
                tenant_id=tenant_config.tenant_id,
                classification_context=tenant_config.classification_context,
                tenant_name=tenant_config.tenant_name,
                region=tenant_config.region,
                model_name=tenant_config.model_name,
                embedding_model_id=tenant_config.embedding_model_id,
                litellm_mode=getattr(tenant_config, "litellm_mode", "proxy"),
                litellm_api_key=None,
                litellm_api_key_secret_ref=api_key_ref,
                litellm_proxy_url=getattr(tenant_config, "litellm_proxy_url", None),
                litellm_team_id=None,
                litellm_team_id_secret_ref=team_id_ref,
                litellm_team_key=None,
                litellm_team_key_secret_ref=team_key_ref,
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
                chunking_strategy=getattr(tenant_config, "chunking_strategy", "paragraph"),
                max_chunk_size=getattr(tenant_config, "max_chunk_size", 500),
                chunk_overlap=getattr(tenant_config, "chunk_overlap", 50),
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
                language=getattr(tenant_config, "language", "en"),
                generate_presigned_url=getattr(
                    tenant_config, "generate_presigned_url", False
                ),
                presigned_url_expiry_minutes=getattr(
                    tenant_config, "presigned_url_expiry_minutes", 1440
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
            api_key_ref, team_id_ref, team_key_ref = self._persist_litellm_secrets(
                tenant_id=tenant_id,
                classification_context=tenant_config.classification_context,
                tenant_config=tenant_config,
            )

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
            tenant_record.litellm_api_key = None
            tenant_record.litellm_api_key_secret_ref = (
                api_key_ref
                or getattr(tenant_config, "litellm_api_key_secret_ref", None)
                or getattr(tenant_record, "litellm_api_key_secret_ref", None)
            )
            tenant_record.litellm_proxy_url = tenant_config.litellm_proxy_url
            tenant_record.litellm_team_id = None
            tenant_record.litellm_team_id_secret_ref = (
                team_id_ref
                or getattr(tenant_config, "litellm_team_id_secret_ref", None)
                or getattr(tenant_record, "litellm_team_id_secret_ref", None)
            )
            tenant_record.litellm_team_key = None
            tenant_record.litellm_team_key_secret_ref = (
                team_key_ref
                or getattr(tenant_config, "litellm_team_key_secret_ref", None)
                or getattr(tenant_record, "litellm_team_key_secret_ref", None)
            )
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
            tenant_record.language = getattr(tenant_config, "language", "en")
            tenant_record.generate_presigned_url = getattr(
                tenant_config, "generate_presigned_url", False
            )
            tenant_record.presigned_url_expiry_minutes = getattr(
                tenant_config, "presigned_url_expiry_minutes", 1440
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
