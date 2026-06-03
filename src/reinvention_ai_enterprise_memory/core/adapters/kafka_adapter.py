"""
Kafka Integration - Event-driven document ingestion
Production-grade Kafka adapter with batch support, DLQ, and error handling
"""

import json
import logging
import os
import time
from datetime import datetime
from typing import Any, Optional

from kafka import KafkaProducer
from kafka.errors import KafkaError, KafkaTimeoutError

logger = logging.getLogger(__name__)


# Module-level serializer functions for Kafka
def _kafka_value_serializer(v):
    """Serialize message value to JSON bytes"""
    return json.dumps(v, default=str).encode("utf-8")


def _kafka_key_serializer(k):
    """Serialize message key to UTF-8 bytes"""
    return k.encode("utf-8") if k else None


class KafkaEventProducer:
    """
    Production-grade Kafka producer with:
    - Singleton pattern for resource efficiency
    - Lazy initialization with connection pooling
    - Batch publishing support
    - Dead Letter Queue (DLQ) support
    - Comprehensive error handling
    - Retry logic with exponential backoff
    """

    _instance: Optional["KafkaEventProducer"] = None
    _producer: KafkaProducer | None = None
    _initialized: bool = False
    _kafka_enabled: bool = True

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self):
        """Initialize Kafka producer configuration"""
        self.kafka_enabled = os.getenv("KAFKA_ENABLED", "false").lower() == "true"
        self.brokers = os.getenv("KAFKA_BROKERS", "localhost:9092").split(",")
        self.topic = os.getenv("KAFKA_TOPIC_INGESTION", "document.ingestion.events")
        self.dlq_topic = os.getenv("KAFKA_TOPIC_DLQ", "document.ingestion.dlq")
        self.max_retries = 3
        self.retry_delay = 1.0  # seconds

    def _ensure_connected(self, retries: int = 3, delay: float = 1.0) -> bool:
        """
        Lazy initialization with retry logic and production-grade configuration

        Args:
            retries: Number of connection attempts
            delay: Delay between retries in seconds

        Returns:
            True if connected, False if failed
        """
        # Use class-level variables for singleton pattern
        if KafkaEventProducer._initialized:
            is_connected = KafkaEventProducer._producer is not None
            logger.info(
                f"🔍 Kafka already initialized: connected={is_connected}, producer={KafkaEventProducer._producer}"
            )
            return is_connected

        logger.info(
            f"🔍 Initializing Kafka producer: kafka_enabled={self.kafka_enabled}, brokers={self.brokers}"
        )

        if not self.kafka_enabled:
            logger.warning(
                "Kafka is DISABLED. Set KAFKA_ENABLED=true to enable async processing."
            )
            KafkaEventProducer._initialized = True
            return False

        for attempt in range(retries):
            try:
                logger.info(
                    f"🔌 Attempting Kafka connection (attempt {attempt + 1}/{retries}): {self.brokers}"
                )

                KafkaEventProducer._producer = KafkaProducer(
                    bootstrap_servers=self.brokers,
                    value_serializer=_kafka_value_serializer,
                    key_serializer=_kafka_key_serializer,
                    acks="all",  # Wait for all replicas to acknowledge
                    retries=5,  # Producer-level retries
                    max_in_flight_requests_per_connection=5,
                    compression_type="gzip",  # Compress large documents
                    max_request_size=104857600,  # 100MB max message size
                    buffer_memory=67108864,  # 64MB buffer
                    batch_size=32768,  # 32KB batches
                    linger_ms=10,  # Wait 10ms to batch messages
                    request_timeout_ms=30000,  # 30 second timeout
                    api_version=(2, 5, 0),  # Kafka API version
                )

                logger.info(f"Kafka producer connected successfully: {self.brokers}")
                KafkaEventProducer._initialized = True
                return True

            except Exception as e:
                logger.error(f"Kafka connection attempt {attempt + 1}/{retries} failed: {e}")
                if attempt < retries - 1:
                    time.sleep(delay * (attempt + 1))  # Exponential backoff

        logger.error(
            f"Failed to connect to Kafka after {retries} attempts. Operating in synchronous mode."
        )
        KafkaEventProducer._initialized = True
        return False

    def publish_ingestion_event(
        self,
        ingestion_id: str,
        tenant_id: str,
        minio_path: str,
        filename: str,
        file_size: int,
        classification_context: str,
        language: str,
        metadata: dict[str, Any] | None = None,
        batch_id: str | None = None,
    ) -> bool:
        """
        Publish single document ingestion event to Kafka

        Args:
            ingestion_id: Unique ingestion identifier
            tenant_id: Tenant identifier
            minio_path: Path in MinIO storage
            filename: Original filename
            file_size: File size in bytes
            classification_context: Classification context (SOP, FAQ, etc.)
            language: Language code
            metadata: Additional metadata
            batch_id: Optional batch identifier

        Returns:
            Success status
        """
        if not self._ensure_connected():
            logger.warning(f"Kafka unavailable - event for {ingestion_id} NOT published")
            return False

        try:
            event = {
                "event_type": "DOCUMENT_INGESTION",
                "ingestion_id": ingestion_id,
                "tenant_id": tenant_id,
                "minio_path": minio_path,
                "filename": filename,
                "file_size": file_size,
                "classification_context": classification_context,
                "language": language,
                "metadata": metadata or {},
                "batch_id": batch_id,
                "timestamp": datetime.utcnow().isoformat(),
                "status": "PENDING",
                "retry_count": 0,
            }

            # LOCAL_PERF_PATCH: use document_id for even partition distribution
            partition_key = document_id or ingestion_id
            future = KafkaEventProducer._producer.send(self.topic, key=partition_key, value=event)
            record_metadata = future.get(timeout=10)

            logger.info(
                f"Event published: ingestion_id={ingestion_id}, "
                f"tenant_id={tenant_id}, partition={record_metadata.partition}, "
                f"topic={record_metadata.topic}, offset={record_metadata.offset}"
            )
            return True

        except KafkaTimeoutError as e:
            logger.error(f"Kafka timeout publishing event {ingestion_id}: {e}")
            return False
        except KafkaError as e:
            logger.error(f"Kafka error publishing event {ingestion_id}: {e}")
            return False
        except Exception as e:
            logger.error(f"Unexpected error publishing event {ingestion_id}: {e}", exc_info=True)
            return False

    def publish_batch_events(self, events: list[dict[str, Any]]) -> dict[str, Any]:
        """
        Publish multiple ingestion events to Kafka in batch (optimized for throughput)

        Args:
            events: List of event dictionaries

        Returns:
            dict: Summary with successful/failed counts and IDs
        """
        if not self._ensure_connected():
            logger.warning(f"Kafka unavailable - {len(events)} events NOT published")
            return {
                "total": len(events),
                "successful": 0,
                "failed": len(events),
                "successful_ids": [],
                "failed_ids": [e.get("document_id") for e in events],
                "error": "Kafka connection not available",
                "published_events": [],
                "failed_events": [
                    {
                        "ingestion_id": event.get("ingestion_id"),
                        "document_id": event.get("document_id"),
                        "tenant_id": event.get("tenant_id"),
                        "trace_id": event.get("trace_id"),
                        "transaction_id": event.get("transaction_id"),
                        "kafka_topic": self.topic,
                        "retry_count": int(event.get("retry_count", 0) or 0),
                        "error": "Kafka connection not available",
                        "fallback_mode": "sync_processing",
                    }
                    for event in events
                ],
            }

        successful_ids = []
        failed_ids = []
        published_events = []
        failed_events = []
        futures = []

        try:
            # Send all events asynchronously (non-blocking) with partition keys
            for event in events:
                try:
                    # Add retry count if not present
                    if "retry_count" not in event:
                        event["retry_count"] = 0

                    # LOCAL_PERF_PATCH: use document_id for even partition distribution
                    partition_key = event.get("document_id") or event.get("ingestion_id")

                    # Comprehensive debug logging
                    logger.debug(
                        f"🔍 DEBUG: About to call send() for event {event.get('ingestion_id')}"
                    )
                    logger.debug(f"🔍 DEBUG: _producer type: {type(KafkaEventProducer._producer)}")
                    logger.debug(f"🔍 DEBUG: _producer value: {KafkaEventProducer._producer}")
                    logger.debug(
                        f"🔍 DEBUG: send method type: {type(KafkaEventProducer._producer.send)}"
                    )
                    logger.debug(
                        f"🔍 DEBUG: send method callable?: {callable(KafkaEventProducer._producer.send)}"
                    )
                    logger.debug(f"🔍 DEBUG: topic: {self.topic}, key: {partition_key}")
                    logger.debug(f"🔍 DEBUG: event keys: {list(event.keys())}")

                    future = KafkaEventProducer._producer.send(
                        self.topic, key=partition_key, value=event
                    )
                    futures.append(
                        {
                            "future": future,
                            "ingestion_id": event.get("ingestion_id"),
                            "document_id": event.get("document_id"),
                            "tenant_id": partition_key,
                            "event": event,
                        }
                    )
                except Exception as e:
                    logger.error(
                        f"Failed to queue event {event.get('ingestion_id')}: {e}", exc_info=True
                    )
                    failed_ids.append(event.get("document_id"))
                    failed_events.append(
                        {
                            "ingestion_id": event.get("ingestion_id"),
                            "document_id": event.get("document_id"),
                            "tenant_id": event.get("tenant_id"),
                            "trace_id": event.get("trace_id"),
                            "transaction_id": event.get("transaction_id"),
                            "kafka_topic": self.topic,
                            "retry_count": int(event.get("retry_count", 0) or 0),
                            "error": str(e),
                            "fallback_mode": "sync_processing",
                        }
                    )

            # Wait for all futures to complete
            logger.info(f"⏳ Waiting for {len(futures)} events to be acknowledged...")
            for item in futures:
                try:
                    record_metadata = item["future"].get(timeout=30)  # 30 second timeout
                    successful_ids.append(item["document_id"])
                    published_events.append(
                        {
                            "ingestion_id": item["event"].get("ingestion_id"),
                            "document_id": item["document_id"],
                            "tenant_id": item["tenant_id"],
                            "trace_id": item["event"].get("trace_id"),
                            "transaction_id": item["event"].get("transaction_id"),
                            "kafka_topic": record_metadata.topic,
                            "partition": record_metadata.partition,
                            "offset": record_metadata.offset,
                            "retry_count": int(item["event"].get("retry_count", 0) or 0),
                        }
                    )
                    logger.debug(
                        f"Batch event published: {item['ingestion_id']} "
                        f"(document={item['document_id']}, tenant={item['tenant_id']}) -> "
                        f"partition={record_metadata.partition}, offset={record_metadata.offset}"
                    )
                except Exception as e:
                    logger.error(f"Failed to publish event {item['ingestion_id']}: {e}")
                    failed_ids.append(item["document_id"])
                    failed_events.append(
                        {
                            "ingestion_id": item["event"].get("ingestion_id"),
                            "document_id": item["document_id"],
                            "tenant_id": item["tenant_id"],
                            "trace_id": item["event"].get("trace_id"),
                            "transaction_id": item["event"].get("transaction_id"),
                            "kafka_topic": self.topic,
                            "retry_count": int(item["event"].get("retry_count", 0) or 0),
                            "error": str(e),
                            "fallback_mode": "sync_processing",
                        }
                    )

            # Flush to ensure all messages sent
            KafkaEventProducer._producer.flush(timeout=10)

            summary = {
                "total": len(events),
                "successful": len(successful_ids),
                "failed": len(failed_ids),
                "successful_ids": successful_ids,
                "failed_ids": failed_ids,
                "published_events": published_events,
                "failed_events": failed_events,
            }

            logger.info(
                f"Batch publish complete: {summary['successful']}/{summary['total']} successful, "
                f"{summary['failed']} failed"
            )
            return summary

        except Exception as e:
            logger.error(f"Unexpected error in batch publish: {e}", exc_info=True)
            return {
                "total": len(events),
                "successful": len(successful_ids),
                "failed": len(events) - len(successful_ids),
                "successful_ids": successful_ids,
                "failed_ids": [
                    e.get("document_id")
                    for e in events
                    if e.get("document_id") not in successful_ids
                ],
                "error": str(e),
                "published_events": published_events,
                "failed_events": failed_events
                + [
                    {
                        "ingestion_id": event.get("ingestion_id"),
                        "document_id": event.get("document_id"),
                        "tenant_id": event.get("tenant_id"),
                        "trace_id": event.get("trace_id"),
                        "transaction_id": event.get("transaction_id"),
                        "kafka_topic": self.topic,
                        "retry_count": int(event.get("retry_count", 0) or 0),
                        "error": str(e),
                        "fallback_mode": "sync_processing",
                    }
                    for event in events
                    if event.get("document_id") not in successful_ids
                ],
            }

    def publish_to_dlq(self, event: dict[str, Any], error_message: str) -> bool:
        """
        Publish failed event to Dead Letter Queue for manual inspection

        Args:
            event: Original event data
            error_message: Error description

        Returns:
            bool: True if published to DLQ successfully
        """
        if not self._ensure_connected():
            logger.error(
                f"Cannot publish to DLQ - Kafka unavailable: {event.get('ingestion_id')}"
            )
            return False

        try:
            dlq_event = {
                **event,
                "dlq_timestamp": datetime.utcnow().isoformat(),
                "error_message": error_message,
                "original_topic": self.topic,
                "retry_count": event.get("retry_count", 0),
            }

            future = KafkaEventProducer._producer.send(self.dlq_topic, value=dlq_event)
            record_metadata = future.get(timeout=10)

            logger.warning(
                f"Event moved to DLQ: ingestion_id={event.get('ingestion_id')}, "
                f"partition={record_metadata.partition}, offset={record_metadata.offset}, "
                f"error='{error_message}'"
            )
            return True

        except Exception as e:
            logger.error(
                f"CRITICAL: Failed to publish to DLQ for {event.get('ingestion_id')}: {e}"
            )
            return False

    def close(self):
        """Close Kafka producer and cleanup resources"""
        if KafkaEventProducer._producer:
            try:
                logger.info("🔌 Flushing and closing Kafka producer...")
                KafkaEventProducer._producer.flush(timeout=5)
                KafkaEventProducer._producer.close(timeout=5)
                logger.info("✅ Kafka producer closed successfully")
            except Exception as e:
                logger.error(f"Error closing Kafka producer: {e}")
            finally:
                KafkaEventProducer._producer = None
                KafkaEventProducer._initialized = False


# Factory function for dependency injection
def get_kafka_producer() -> KafkaEventProducer:
    """Get or create Kafka producer singleton instance"""
    return KafkaEventProducer()
