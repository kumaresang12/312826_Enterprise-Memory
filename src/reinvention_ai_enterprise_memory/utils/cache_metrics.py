"""
Cache Metrics Tracker

This module provides utilities for tracking cache performance metrics including:
- Cache hit rate
- Cache miss rate
- Retrieval latency
- Cache operations count

Metrics can be exposed for monitoring and observability purposes.
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class CacheMetrics:
    """
    Data class for cache performance metrics.
    """
    cache_hits: int = 0
    cache_misses: int = 0
    
    cache_hit_latency_sum: float = 0.0
    cache_miss_latency_sum: float = 0.0
    retrieval_latency_sum: float = 0.0
    
    cache_set_operations: int = 0
    cache_invalidations: int = 0
    cache_errors: int = 0

    last_reset: datetime = field(default_factory=datetime.utcnow)
    
    @property
    def total_requests(self) -> int:
        """Total number of cache lookup requests."""
        return self.cache_hits + self.cache_misses
    
    @property
    def hit_rate(self) -> float:
        """Cache hit rate as a percentage (0-100)."""
        if self.total_requests == 0:
            return 0.0
        return (self.cache_hits / self.total_requests) * 100
    
    @property
    def miss_rate(self) -> float:
        """Cache miss rate as a percentage (0-100)."""
        if self.total_requests == 0:
            return 0.0
        return (self.cache_misses / self.total_requests) * 100
    
    @property
    def avg_cache_hit_latency(self) -> float:
        """Average cache hit latency in milliseconds."""
        if self.cache_hits == 0:
            return 0.0
        return self.cache_hit_latency_sum / self.cache_hits
    
    @property
    def avg_cache_miss_latency(self) -> float:
        """Average cache miss latency (cache lookup + DB retrieval) in milliseconds."""
        if self.cache_misses == 0:
            return 0.0
        return self.cache_miss_latency_sum / self.cache_misses
    
    @property
    def avg_retrieval_latency(self) -> float:
        """Average retrieval latency (DB query only, not including cache lookup) in milliseconds."""
        if self.cache_misses == 0:
            return 0.0
        return self.retrieval_latency_sum / self.cache_misses
    
    def to_dict(self) -> dict:
        """Convert metrics to dictionary for JSON serialization."""
        return {
            "cache_hits": self.cache_hits,
            "cache_misses": self.cache_misses,
            "total_requests": self.total_requests,
            "hit_rate_percentage": round(self.hit_rate, 2),
            "miss_rate_percentage": round(self.miss_rate, 2),
            "avg_cache_hit_latency_ms": round(self.avg_cache_hit_latency, 2),
            "avg_cache_miss_latency_ms": round(self.avg_cache_miss_latency, 2),
            "avg_retrieval_latency_ms": round(self.avg_retrieval_latency, 2),
            "cache_set_operations": self.cache_set_operations,
            "cache_invalidations": self.cache_invalidations,
            "cache_errors": self.cache_errors,
            "last_reset": self.last_reset.isoformat(),
        }


class CacheMetricsTracker:
    """
    Singleton tracker for cache performance metrics.
    
    Tracks cache operations and performance metrics, supporting both global
    metrics and per-tenant metrics.
    
    Note:
        This implementation does not provide built-in thread safety. In multi-threaded
        or multi-worker deployments, concurrent access may lead to inconsistent metrics.
        If precise metrics are required across multiple workers, consider using external
        synchronization or a centralized metrics store (e.g., Redis counters).
    """
    
    _instance: Optional['CacheMetricsTracker'] = None
    _metrics: CacheMetrics = CacheMetrics()
    _tenant_metrics: dict[str, CacheMetrics] = {}
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def _get_tenant_metrics(self, tenant_id: str) -> CacheMetrics:
        """
        Get or create metrics for a specific tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            CacheMetrics instance for the tenant
        """
        if tenant_id not in self._tenant_metrics:
            self._tenant_metrics[tenant_id] = CacheMetrics()
        return self._tenant_metrics[tenant_id]
    
    def record_cache_hit(self, latency_ms: float, tenant_id: Optional[str] = None):
        """
        Record a cache hit operation.
        
        Args:
            latency_ms: Latency of the cache hit in milliseconds
            tenant_id: Optional tenant identifier for tenant-specific tracking
        """
        # Always record globally
        self._metrics.cache_hits += 1
        self._metrics.cache_hit_latency_sum += latency_ms
        
        # Also record per-tenant if tenant_id provided
        if tenant_id:
            tenant_metrics = self._get_tenant_metrics(tenant_id)
            tenant_metrics.cache_hits += 1
            tenant_metrics.cache_hit_latency_sum += latency_ms
        
        logger.debug(f"Cache HIT recorded - latency: {latency_ms:.2f}ms, tenant: {tenant_id or 'global'}")
    
    def record_cache_miss(self, cache_lookup_latency_ms: float, retrieval_latency_ms: float, tenant_id: Optional[str] = None):
        """
        Record a cache miss operation.
        
        Args:
            cache_lookup_latency_ms: Latency of the cache lookup in milliseconds
            retrieval_latency_ms: Latency of the database retrieval in milliseconds
            tenant_id: Optional tenant identifier for tenant-specific tracking
        """
        total_latency = cache_lookup_latency_ms + retrieval_latency_ms
        
        # Always record globally
        self._metrics.cache_misses += 1
        self._metrics.cache_miss_latency_sum += total_latency
        self._metrics.retrieval_latency_sum += retrieval_latency_ms
        
        # Also record per-tenant if tenant_id provided
        if tenant_id:
            tenant_metrics = self._get_tenant_metrics(tenant_id)
            tenant_metrics.cache_misses += 1
            tenant_metrics.cache_miss_latency_sum += total_latency
            tenant_metrics.retrieval_latency_sum += retrieval_latency_ms
        
        logger.debug(
            f"Cache MISS recorded - cache_lookup: {cache_lookup_latency_ms:.2f}ms, "
            f"retrieval: {retrieval_latency_ms:.2f}ms, total: {total_latency:.2f}ms, "
            f"tenant: {tenant_id or 'global'}"
        )
    
    def record_cache_set(self, tenant_id: Optional[str] = None):
        """
        Record a cache set operation.
        
        Args:
            tenant_id: Optional tenant identifier for tenant-specific tracking
        """
        self._metrics.cache_set_operations += 1
        
        if tenant_id:
            tenant_metrics = self._get_tenant_metrics(tenant_id)
            tenant_metrics.cache_set_operations += 1
    
    def record_cache_invalidation(self, count: int = 1, tenant_id: Optional[str] = None):
        """
        Record cache invalidation operation(s).
        
        Args:
            count: Number of cache entries invalidated
            tenant_id: Optional tenant identifier for tenant-specific tracking
        """
        self._metrics.cache_invalidations += count
        
        if tenant_id:
            tenant_metrics = self._get_tenant_metrics(tenant_id)
            tenant_metrics.cache_invalidations += count
    
    def record_cache_error(self, tenant_id: Optional[str] = None):
        """
        Record a cache error.
        
        Args:
            tenant_id: Optional tenant identifier for tenant-specific tracking
        """
        self._metrics.cache_errors += 1
        
        if tenant_id:
            tenant_metrics = self._get_tenant_metrics(tenant_id)
            tenant_metrics.cache_errors += 1
    
    def get_metrics(self) -> dict:
        """
        Get current global cache metrics.
        
        Returns:
            Dictionary with global cache metrics
        """
        return self._metrics.to_dict()
    
    def get_tenant_metrics(self, tenant_id: str) -> dict:
        """
        Get cache metrics for a specific tenant.
        
        Args:
            tenant_id: Tenant identifier
            
        Returns:
            Dictionary with tenant-specific cache metrics
        """
        if tenant_id not in self._tenant_metrics:
            # Return empty metrics if tenant has no recorded activity
            return CacheMetrics().to_dict()
        return self._tenant_metrics[tenant_id].to_dict()
    
    def get_all_tenant_metrics(self) -> dict[str, dict]:
        """
        Get cache metrics for all tenants.
        
        Returns:
            Dictionary mapping tenant_id to their metrics
        """
        return {
            tenant_id: metrics.to_dict()
            for tenant_id, metrics in self._tenant_metrics.items()
        }
    
    def reset_metrics(self):
        """Reset all global metrics to zero."""
        self._metrics = CacheMetrics()
        logger.info("Global cache metrics reset")
    
    def reset_tenant_metrics(self, tenant_id: str):
        """
        Reset metrics for a specific tenant.
        
        Args:
            tenant_id: Tenant identifier
        """
        if tenant_id in self._tenant_metrics:
            self._tenant_metrics[tenant_id] = CacheMetrics()
            logger.info(f"Cache metrics reset for tenant: {tenant_id}")
        else:
            logger.warning(f"No metrics found for tenant: {tenant_id}")
    
    def reset_all_tenant_metrics(self):
        """Reset all tenant-specific metrics."""
        self._tenant_metrics.clear()
        logger.info("All tenant-specific cache metrics reset")
    
    def log_metrics_summary(self):
        """Log a summary of current cache metrics."""
        metrics = self.get_metrics()
        logger.info(
            f"Cache Metrics Summary - "
            f"Hits: {metrics['cache_hits']}, "
            f"Misses: {metrics['cache_misses']}, "
            f"Hit Rate: {metrics['hit_rate_percentage']:.2f}%, "
            f"Avg Hit Latency: {metrics['avg_cache_hit_latency_ms']:.2f}ms, "
            f"Avg Miss Latency: {metrics['avg_cache_miss_latency_ms']:.2f}ms"
        )


class CacheTimer:
    """
    Context manager for timing cache operations.
    
    Usage:
        with CacheTimer() as timer:
            # ... perform operation ...
        latency_ms = timer.elapsed_ms
    """
    
    def __init__(self):
        self.start_time: Optional[float] = None
        self.end_time: Optional[float] = None
    
    def __enter__(self):
        self.start_time = time.perf_counter()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.perf_counter()
    
    @property
    def elapsed_ms(self) -> float:
        """Get elapsed time in milliseconds."""
        if self.start_time is None:
            return 0.0
        end = self.end_time if self.end_time is not None else time.perf_counter()
        return (end - self.start_time) * 1000.0


# Singleton instance
def get_cache_metrics_tracker() -> CacheMetricsTracker:
    """
    Get singleton instance of cache metrics tracker.
    
    Returns:
        CacheMetricsTracker instance
    """
    return CacheMetricsTracker()
