"""
Batch Ingestion Orchestrator - Extends ingestion orchestrator for batch operations
Optimized for high-throughput batch document processing with Kafka
"""

import logging
from datetime import datetime
from typing import Any

from src.reinvention_ai_enterprise_memory.core.adapters import (
    get_kafka_producer,
    get_redis_adapter,
)

from .ingestion_orchestrator import IngestionOrchestrator

logger = logging.getLogger(__name__)


class BatchIngestionOrchestrator(IngestionOrchestrator):
    """
    Extends IngestionOrchestrator with batch-specific methods
    Optimized for processing multiple documents concurrently
    """

    def __init__(self):
        """
        Initialize only the dependencies required by batch upload API.

        Batch ingestion endpoint should not hard-fail when Milvus is unavailable,
        because embeddings are processed asynchronously by Kafka consumers.
        """
        self.kafka_producer = get_kafka_producer()
        self.redis = get_redis_adapter()

    def emit_batch_ingestion_events(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Emit multiple ingestion events to Kafka in batch (optimized for throughput)

        Args:
            events: List of event dictionaries containing ingestion details

        Returns:
            dict: Summary of published events with success/failure counts
        """
        try:
            logger.info(f"📤 Emitting batch of {len(events)} events to Kafka...")

            # Use the batch publishing method from Kafka producer
            result = self.kafka_producer.publish_batch_events(events)

            if result.get("successful", 0) > 0:
                logger.info(
                    f"✅ Batch events published: {result.get('successful')}/{result.get('total')} successful"
                )

            if result.get("failed", 0) > 0:
                logger.warning(
                    f"⚠️ Some batch events failed: {result.get('failed')}/{result.get('total')} failed"
                )

            return result

        except Exception as e:
            logger.error(f"❌ Error emitting batch events: {e}", exc_info=True)
            return {
                "total": len(events),
                "successful": 0,
                "failed": len(events),
                "error": str(e),
                "successful_ids": [],
                "failed_ids": [e.get("ingestion_id") for e in events],
            }

    def cache_batch_metadata(
        self,
        batch_id: str,
        ingestions: list[dict[str, Any]],
        tenant_id: str,
        classification_context: str,
        language: str,
        ttl_seconds: int = 86400,  # 24 hours
    ) -> bool:
        """
        Cache batch-level metadata in Redis for fast status queries

        Args:
            batch_id: Batch identifier
            ingestions: List of ingestion metadata dictionaries
            tenant_id: Tenant identifier
            classification_context: Classification context
            language: Language code
            ttl_seconds: Cache TTL in seconds

        Returns:
            bool: Success status
        """
        try:
            batch_metadata = {
                "batch_id": batch_id,
                "tenant_id": tenant_id,
                "classification_context": classification_context,
                "language": language,
                "total_documents": len(ingestions),
                "ingestion_ids": [ing.get("ingestion_id") for ing in ingestions],
                "created_at": datetime.utcnow().isoformat(),
                "status": "PENDING",
            }

            # Cache batch metadata
            redis_key = f"batch:{batch_id}"
            success = self.redis.set(redis_key, batch_metadata, ttl=ttl_seconds)

            if success:
                logger.info(
                    f"✅ Cached batch metadata: {batch_id} with {len(ingestions)} documents"
                )

            return success

        except Exception as e:
            logger.error(f"❌ Failed to cache batch metadata: {e}")
            return False

    def get_batch_status_from_cache(self, batch_id: str) -> dict[str, Any]:
        """
        Get batch status from Redis cache

        Args:
            batch_id: Batch identifier

        Returns:
            dict: Batch metadata or empty dict if not found
        """
        try:
            redis_key = f"batch:{batch_id}"
            metadata = self.redis.get(redis_key)

            if metadata:
                logger.debug(f"✅ Retrieved batch metadata from cache: {batch_id}")
                return metadata
            logger.debug(f"⚠️ Batch metadata not in cache: {batch_id}")
            return {}

        except Exception as e:
            logger.error(f"❌ Error retrieving batch metadata from cache: {e}")
            return {}

    def update_batch_status_in_cache(
        self, batch_id: str, status: str, additional_data: dict[str, Any] = None
    ) -> bool:
        """
        Update batch status in Redis cache

        Args:
            batch_id: Batch identifier
            status: New status
            additional_data: Additional metadata to merge

        Returns:
            bool: Success status
        """
        try:
            redis_key = f"batch:{batch_id}"

            # Get current metadata
            current_metadata = self.redis.get(redis_key)
            if not current_metadata:
                logger.warning(f"⚠️ Batch metadata not found in cache: {batch_id}")
                return False

            # Update status and merge additional data
            current_metadata["status"] = status
            current_metadata["updated_at"] = datetime.utcnow().isoformat()

            if additional_data:
                current_metadata.update(additional_data)

            # Save updated metadata
            success = self.redis.set(redis_key, current_metadata, ttl=86400)

            if success:
                logger.info(f"✅ Updated batch status in cache: {batch_id} -> {status}")

            return success

        except Exception as e:
            logger.error(f"❌ Failed to update batch status in cache: {e}")
            return False


def get_batch_ingestion_orchestrator() -> BatchIngestionOrchestrator:
    """Factory function to get batch ingestion orchestrator instance"""
    return BatchIngestionOrchestrator()
