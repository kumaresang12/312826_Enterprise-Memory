"""
Redis Cache Adapter - Short-term caching and queuing
Modular design to support Redis for ingestion status, metadata caching, and distributed locking
"""

import json
import logging
from typing import Any, Optional, Dict
import redis
from redis import Redis
from contextlib import contextmanager
import os

logger = logging.getLogger(__name__)


class RedisAdapter:
    """Singleton Redis adapter for caching and queuing"""
    
    _instance: Optional['RedisAdapter'] = None
    _redis_client: Optional[Redis] = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(RedisAdapter, cls).__new__(cls)
        return cls._instance
    
    def __init__(self):
        """Initialize Redis connection"""
        if self._redis_client is None:
            try:
                self._redis_client = redis.Redis(
                    host=os.getenv('REDIS_HOST'),
                    port=int(os.getenv('REDIS_PORT')),
                    db=int(os.getenv('REDIS_DB')),
                    password=os.getenv('REDIS_PASSWORD') or None,
                    ssl=os.getenv('REDIS_SSL').lower() == 'true',
                    decode_responses=True
                )
                # Test connection
                self._redis_client.ping()
                logger.info("Redis connection established")
            except Exception as e:
                logger.error(f"Failed to connect to Redis: {e}")
                raise
    
    @property
    def client(self) -> Redis:
        """Get Redis client"""
        if self._redis_client is None:
            raise RuntimeError("Redis client not initialized")
        return self._redis_client
    
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> bool:
        """
        Set value in cache
        
        Args:
            key: Cache key
            value: Value to cache (automatically serialized if dict/list)
            ttl: Time-to-live in seconds
            
        Returns:
            Success status
        """
        try:
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            self._redis_client.set(key, value, ex=ttl)
            logger.debug(f"Redis SET: {key}")
            return True
        except Exception as e:
            logger.error(f"Redis SET error for {key}: {e}")
            return False
    
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache
        
        Args:
            key: Cache key
            
        Returns:
            Cached value or None if not found
        """
        try:
            value = self._redis_client.get(key)
            if value is None:
                return None
            
            # Try to deserialize JSON
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        except Exception as e:
            logger.error(f"Redis GET error for {key}: {e}")
            return None
    
    def delete(self, key: str) -> bool:
        """
        Delete key from cache
        
        Args:
            key: Cache key
            
        Returns:
            Success status
        """
        try:
            self._redis_client.delete(key)
            logger.debug(f"Redis DELETE: {key}")
            return True
        except Exception as e:
            logger.error(f"Redis DELETE error for {key}: {e}")
            return False
    
    def exists(self, key: str) -> bool:
        """Check if key exists"""
        try:
            return self._redis_client.exists(key) > 0
        except Exception as e:
            logger.error(f"Redis EXISTS error for {key}: {e}")
            return False
    
    def incr(self, key: str, amount: int = 1) -> Optional[int]:
        """Increment counter"""
        try:
            return self._redis_client.incrby(key, amount)
        except Exception as e:
            logger.error(f"Redis INCR error for {key}: {e}")
            return None
    
    def lpush(self, key: str, *values: Any) -> Optional[int]:
        """Push values to list (queue)"""
        try:
            serialized_values = [
                json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                for v in values
            ]
            return self._redis_client.lpush(key, *serialized_values)
        except Exception as e:
            logger.error(f"Redis LPUSH error for {key}: {e}")
            return None
    
    def rpop(self, key: str) -> Optional[Any]:
        """Pop value from list (queue)"""
        try:
            value = self._redis_client.rpop(key)
            if value is None:
                return None
            try:
                return json.loads(value)
            except (json.JSONDecodeError, TypeError):
                return value
        except Exception as e:
            logger.error(f"Redis RPOP error for {key}: {e}")
            return None
    
    def hset(self, key: str, mapping: Dict[str, Any]) -> bool:
        """Set hash fields"""
        try:
            serialized_mapping = {}
            for k, v in mapping.items():
                serialized_mapping[k] = (
                    json.dumps(v) if isinstance(v, (dict, list)) else str(v)
                )
            self._redis_client.hset(key, mapping=serialized_mapping)
            return True
        except Exception as e:
            logger.error(f"Redis HSET error for {key}: {e}")
            return False
    
    def hgetall(self, key: str) -> Optional[Dict[str, Any]]:
        """Get all hash fields"""
        try:
            data = self._redis_client.hgetall(key)
            result = {}
            for k, v in data.items():
                try:
                    result[k] = json.loads(v)
                except (json.JSONDecodeError, TypeError):
                    result[k] = v
            return result if result else None
        except Exception as e:
            logger.error(f"Redis HGETALL error for {key}: {e}")
            return None
    
    @contextmanager
    def pipeline(self):
        """Context manager for pipeline operations"""
        pipe = self._redis_client.pipeline()
        try:
            yield pipe
            pipe.execute()
        except Exception as e:
            logger.error(f"Redis pipeline error: {e}")
            pipe.reset()
            raise
    
    def close(self):
        """Close Redis connection"""
        if self._redis_client:
            self._redis_client.close()
            logger.info("Redis connection closed")


def get_redis_adapter() -> RedisAdapter:
    """Factory function to get Redis adapter singleton"""
    return RedisAdapter()
