"""
Redis Cache Service for Vector Retrieval Results

This module provides Redis-based caching for vector retrieval results to reduce
repeated computation and improve response time.

Features:
- Cache lookup before Milvus query execution
- Cache storage after Milvus retrieval results
- Configurable TTL for cache entries
- Safe fallback behavior when Redis is unavailable
- Connection pooling and error handling
"""

import json
import logging
import os
from typing import Any, Optional, Dict

import redis
from redis.connection import ConnectionPool

logger = logging.getLogger(__name__)


class RedisCacheService:
    """
    Service for caching vector retrieval results in Redis.
    
    Implements tenant-aware caching with configurable TTL and safe fallback
    when Redis is unavailable.
    """
    
    _pool: Optional[ConnectionPool] = None
    _instance: Optional['RedisCacheService'] = None
    
    def __init__(self):
        """Initialize Redis cache service with connection pooling."""
        self.enabled = os.getenv("CACHE_ENABLED", "true").lower() == "true"
        self.default_ttl = int(os.getenv("CACHE_TTL_SECONDS", "3600"))  # Default: 1 hour
        self.redis_client: Any = None 
        self.is_available = False
        
        if self.enabled:
            try:
                self._initialize_connection()
            except Exception as e:
                logger.error(f"Failed to initialize Redis connection: {e}", exc_info=True)
                self.is_available = False
    
    def _initialize_connection(self):
        """Initialize Redis connection with pooling."""
        redis_url = os.getenv("REDIS_URL")
        
        if redis_url:
            self.redis_client = redis.from_url(
                redis_url,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                retry_on_timeout=True,
                health_check_interval=30,
            )
        else:
            redis_host = os.getenv("REDIS_HOST", "localhost")
            redis_port = int(os.getenv("REDIS_PORT", "6379"))
            redis_db = int(os.getenv("REDIS_DB", "0"))
            redis_password = os.getenv("REDIS_PASSWORD")
            
            self.redis_client = redis.Redis(
                host=redis_host,
                port=redis_port,
                db=redis_db,
                password=redis_password if redis_password else None,
                decode_responses=True,
                socket_connect_timeout=2,
                socket_timeout=2,
                retry_on_timeout=True,
                health_check_interval=30,
            )
        
        if self.redis_client:
            self.redis_client.ping()
            self.is_available = True
            logger.info("Redis cache service initialized successfully")
    
    def _serialize_results(self, results: Any) -> str:
        """
        Serialize retrieval results for caching.
        
        Args:
            results: Retrieval results (list of chunks or other data)
            
        Returns:
            JSON string representation
        """
        if isinstance(results, list):
            serialized = []
            for item in results:
                if hasattr(item, 'model_dump'):
                    # Pydantic model
                    serialized.append(item.model_dump())
                elif hasattr(item, '__dict__'):
                    # Regular object
                    serialized.append(item.__dict__)
                else:
                    # Primitive type
                    serialized.append(item)
            return json.dumps(serialized)
        elif hasattr(results, 'model_dump'):
            return json.dumps(results.model_dump())
        else:
            return json.dumps(results)
    
    def _deserialize_results(self, cached_data: str) -> Any:
        """
        Deserialize cached retrieval results.
        
        Args:
            cached_data: JSON string from cache
            
        Returns:
            Deserialized results (list of dictionaries or other data)
        """
        return json.loads(cached_data)
    
    def get(
        self,
        cache_key: str,
    ) -> Optional[Any]:
        """
        Retrieve cached retrieval results from Redis.
        
        Args:
            cache_key: The cache key to lookup
            
        Returns:
            Cached results if found and valid, None otherwise
        """
        if not self.enabled or not self.is_available or not self.redis_client:
            return None
        
        try:
            cached_data = self.redis_client.get(cache_key)
            
            if cached_data:
                logger.info(f"Cache HIT for key: {cache_key[:50]}...")
                results = self._deserialize_results(str(cached_data))
                return results
            else:
                logger.info(f"Cache MISS for key: {cache_key[:50]}...")
                return None
                
        except redis.ConnectionError as e:
            logger.warning(f"Redis connection error during GET: {e}. Falling back to database query.")
            self.is_available = False
            return None
        except Exception as e:
            logger.error(f"Error retrieving from cache: {e}", exc_info=True)
            return None
    
    def set(
        self,
        cache_key: str,
        results: Any,
        ttl: Optional[int] = None,
    ) -> bool:
        """
        Store retrieval results in Redis cache.
        
        Args:
            cache_key: The cache key to store under
            results: The retrieval results to cache
            ttl: Time-to-live in seconds (None = use default)
            
        Returns:
            True if successfully cached, False otherwise
        """
        if not self.enabled or not self.is_available or not self.redis_client:
            return False
        
        try:
            ttl_seconds = ttl if ttl is not None else self.default_ttl
            
            serialized_data = self._serialize_results(results)

            self.redis_client.setex(
                name=cache_key,
                time=ttl_seconds,
                value=serialized_data,
            )
            
            logger.info(f"Cache SET for key: {cache_key[:50]}... (TTL: {ttl_seconds}s)")
            return True
            
        except redis.ConnectionError as e:
            logger.warning(f"Redis connection error during SET: {e}. Continuing without caching.")
            self.is_available = False
            return False
        except Exception as e:
            logger.error(f"Error storing to cache: {e}", exc_info=True)
            return False
    
    def delete(self, cache_key: str) -> bool:
        """
        Delete a specific cache entry.
        
        Args:
            cache_key: The cache key to delete
            
        Returns:
            True if successfully deleted, False otherwise
        """
        if not self.enabled or not self.is_available or not self.redis_client:
            return False
        
        try:
            result = self.redis_client.delete(cache_key)
            if result > 0:
                logger.info(f"Cache DELETE for key: {cache_key[:50]}...")
                return True
            return False
        except redis.ConnectionError as e:
            logger.warning(f"Redis connection error during DELETE: {e}. Continuing without cache deletion.")
            self.is_available = False
            return False
        except Exception as e:
            logger.error(f"Error deleting cache key: {e}", exc_info=True)
            return False
    
    def delete_by_pattern(self, pattern: str) -> int:
        """
        Delete all cache entries matching a pattern.
        
        Uses Redis SCAN to efficiently iterate through keys without blocking.
        This is crucial for cache invalidation during document amendments.
        
        Args:
            pattern: Redis pattern (e.g., "em:cache:*:doc:abc-123:*")
            
        Returns:
            Number of keys deleted
        """
        if not self.enabled or not self.is_available or not self.redis_client:
            return 0
        
        try:
            deleted_count = 0
            cursor = 0
            
            # Use SCAN for safe iteration (non-blocking)
            while True:
                cursor, keys = self.redis_client.scan(
                    cursor=cursor,
                    match=pattern,
                    count=100  # Process 100 keys at a time
                )
                
                if keys:
                    # Delete keys in pipeline for efficiency
                    pipeline = self.redis_client.pipeline()
                    for key in keys:
                        pipeline.delete(key)
                    results = pipeline.execute()
                    deleted_count += sum(results)
                
                # SCAN returns 0 when iteration is complete
                if cursor == 0:
                    break
            
            if deleted_count > 0:
                logger.info(f"Cache INVALIDATION: Deleted {deleted_count} keys matching pattern: {pattern[:80]}...")
            
            return deleted_count
            
        except redis.ConnectionError as e:
            logger.warning(f"Redis connection error during DELETE_BY_PATTERN: {e}. Continuing without cache invalidation.")
            self.is_available = False
            return 0
        except Exception as e:
            logger.error(f"Error deleting by pattern '{pattern}': {e}", exc_info=True)
            return 0
    
    def health_check(self) -> Dict[str, Any]:
        """
        Check Redis health status.
        
        Returns:
            Dictionary with health status information
        """
        if not self.enabled:
            return {
                "enabled": False,
                "available": False,
                "status": "disabled",
            }
        
        try:
            if self.redis_client:
                self.redis_client.ping()
                self.is_available = True

                info = self.redis_client.info("stats")
                
                return {
                    "enabled": True,
                    "available": True,
                    "status": "healthy",
                    "keyspace_hits": int(info.get("keyspace_hits", 0)) if isinstance(info, dict) else 0,
                    "keyspace_misses": int(info.get("keyspace_misses", 0)) if isinstance(info, dict) else 0,
                }
            else:
                return {
                    "enabled": True,
                    "available": False,
                    "status": "not_initialized",
                }
        except Exception as e:
            self.is_available = False
            return {
                "enabled": True,
                "available": False,
                "status": "unhealthy",
                "error": str(e),
            }
    
    def close(self):
        """Close Redis connection."""
        if self.redis_client:
            try:
                self.redis_client.close()
                logger.info("Redis connection closed")
            except Exception as e:
                logger.error(f"Error closing Redis connection: {e}")


# Singleton instance
_cache_service_instance: Optional[RedisCacheService] = None


def get_redis_cache_service() -> RedisCacheService:
    """
    Get singleton instance of Redis cache service.
    
    Returns:
        RedisCacheService instance
    """
    global _cache_service_instance
    if _cache_service_instance is None:
        _cache_service_instance = RedisCacheService()
    return _cache_service_instance
