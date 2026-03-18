# Redis Embedding Cache Project

A high-performance caching solution for text embeddings using Redis and HuggingFace transformers. This project demonstrates efficient caching strategies with comprehensive testing and performance benchmarking.

## Overview

This project implements a Redis-backed embedding cache that:
- **Caches text embeddings** to reduce redundant computation
- **Achieves meaningful hit rates** (>50%) on realistic workloads
- **Significantly improves latency** through caching (cache hit latency much lower than uncached)
- **Manages memory efficiently** with bounded cache size
- **Validates cache invalidation** on data updates

## Project Structure

```
├── redis_embedding_cache.py          # Core caching implementation
├── redis_embedding_cache_dummy.py    # Dummy implementation for testing
├── main.py                           # Example usage
├── docker-compose.yml                # Docker Compose configuration
├── Dockerfile                        # Container setup
├── requirements.txt                  # Python dependencies
├── data/
│   └── synthetic_workload.csv        # Test workload data
├── test/                             # Comprehensive test suite
│   ├── test_cache_hit_rate.py       # Hit rate validation
│   ├── test_cache_latency.py        # Latency comparison
│   ├── test_cache_invalidation.py   # Invalidation testing
│   ├── test_cache_memory_filling.py # Memory management
│   └── test_cache_size.py           # Size constraints
├── results/                          # Test results and visualizations
└── benchmark_*.py                    # Performance benchmarks
```

## Prerequisites

- **Docker** and **Docker Compose** installed
- Windows, macOS, or Linux

## Quick Start

### Run with Docker Compose

The entire project runs in containers with a single command:

```bash
docker-compose up --build
```

This will:
1. Start a **Redis service** with 750MB memory limit and LRU eviction policy
2. Build the test container with all dependencies
3. Run the **complete test suite** automatically
4. Save test results and visualizations in `results/`
5. Display test output in the console

The Redis container includes a health check, so the tests only start after Redis is ready.

### Manual Setup (Optional - for local development)

If you prefer to run locally without Docker:

```bash
# Install dependencies
pip install -r requirements.txt

# Start Redis (requires Redis server running on localhost:6379)
# Then run tests
pytest test/ -v -s
```

## Features & Test Results

### 1. **Cache Hit Latency Significantly Lower Than Uncached** ✓

The cache dramatically reduces response time for repeated queries:

![Latency Comparison](results/latency_comparison.png)


**Test:** `test_cache_latency.py`
- Compares latency of cached vs. uncached embeddings
- Validates that cache hits are orders of magnitude faster
- Demonstrates consistent performance across multiple queries

### 2. **Meaningful Hit Rate on Synthetic Workload** ✓

The cache achieves >50% hit rate on realistic workloads:

![Hit Rate Workload](results/hit_rate_workload.png)

**Test:** `test_cache_hit_rate.py`
- Uses synthetic workload with query repetition patterns
- Measures cache hit rate across the test suite
- Validates that frequently accessed queries are cached effectively

### 3. **Invalidation Works on Memory Update** ✓

Cache entries are properly invalidated when underlying data changes:

![Memory Filling](results/memory_management.png)

**Test:** `test_cache_invalidation.py`
- Stores embeddings in cache
- Modifies source data
- Validates that cache entries are properly invalidated
- Ensures consistency between cache and source of truth

### 4. **Cache Size Bounded Appropriately** ✓

Memory usage is controlled and stays within limits:

![Cache Scalability](results/memory_filling_2000_entries.png)
**Tests:** `test_cache_memory_filling.py` and `test_cache_size.py`
- Redis configured with 750MB max memory
- LRU eviction policy removes least recently used items
- Cache size remains bounded even with large workloads
- Memory-efficient embedding storage using NumPy serialization

## Configuration

### Redis Configuration

The Redis service runs with the following configuration (in `docker-compose.yml`):

```yaml
redis:
  image: redis:7-alpine
  ports:
    - "6379:6379"
  command: redis-server --maxmemory 750mb --maxmemory-policy allkeys-lru
```

**Key settings:**
- **Max Memory:** 750MB
- **Eviction Policy:** allkeys-lru (removes least recently used keys when memory limit is reached)
- **Health Check:** Every 5 seconds to ensure readiness

### Embedding Model

- **Model:** `all-MiniLM-L6-v2` (HuggingFace)
- **Dimensions:** 384-dimensional embeddings
- **Size:** ~22MB (lightweight and fast)
- **Method:** Mean pooling of token embeddings

### Cache Settings

- **TTL (Time-To-Live):** 1 hour (3600 seconds)
- **Storage:** Redis (in-memory)
- **Serialization:** JSON for cache keys, NumPy arrays for embeddings

## Test Suite

The project includes comprehensive tests that validate all acceptance criteria:

| Test | File | Purpose |
|------|------|---------|
| Cache Hit Rate | `test_cache_hit_rate.py` | Validate >50% hit rate on workload |
| Cache Latency | `test_cache_latency.py` | Validate latency improvement |
| Cache Invalidation | `test_cache_invalidation.py` | Validate invalidation on updates |
| Memory Management | `test_cache_memory_filling.py` | Validate bounded memory usage |
| Cache Size | `test_cache_size.py` | Validate size constraints |

### Running Tests

**With Docker Compose** (recommended):
```bash
docker-compose up --build
```

**With pytest** (local development):
```bash
pytest test/ -v -s --tb=short
```

**Run specific test:**
```bash
pytest test/test_cache_latency.py -v -s
```

## API Usage

### Basic Usage

```python
from redis_embedding_cache import get_or_create_embedding

# Get or create embedding (returns cached version if available)
embedding = get_or_create_embedding("What is Redis?")
print(f"Embedding shape: {embedding.shape}")  # (384,)
```

### Cache Management

```python
from redis_embedding_cache import (
    get_or_create_embedding,
    invalidate_cache,
    invalidate_all_cache,
    get_cache_info
)

# Invalidate specific query
invalidate_cache("What is Redis?")

# Clear all cached embeddings
invalidate_all_cache()

# Get cache statistics
info = get_cache_info()
print(f"Cache size: {info['cache_size']} entries")
print(f"Memory used: {info['memory_used']} bytes")
```

## Performance Benchmarks

The project includes benchmark scripts for performance analysis:

- **`benchmark_cache_hit.py`** - Measures performance of cache hits
- **`benchmark_cache_miss.py`** - Measures performance of cache misses
- **`benchmark_cache.py`** - Comprehensive performance comparison

Run benchmarks:
```bash
python benchmark_cache.py
```

Results are saved to `cache_hit_latencies.txt` and `cache_miss_latencies.txt`.

## Results Output

All test results and visualizations are saved to the `results/` folder:

- **Latency charts** - Comparison of cached vs. uncached performance
- **Hit rate charts** - Cache effectiveness metrics
- **Memory usage charts** - Cache scalability and memory management
- **Test logs** - Detailed test execution output

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| redis | 5.0.1 | Redis client library |
| pytest | 7.4.3 | Testing framework |
| numpy | 1.24.3 | Array operations |
| matplotlib | 3.8.2 | Visualization |
| pandas | 2.1.3 | Data analysis |
| transformers | 4.35.0 | HuggingFace models |
| torch | Latest | PyTorch (required by transformers) |

## Development

### Local Development Workflow

```bash
# Install dependencies
pip install -r requirements.txt

# Start local Redis (requires Redis installed)
redis-server --port 6379 --maxmemory 750mb --maxmemory-policy allkeys-lru

# In another terminal, run tests
pytest test/ -v -s

# Or run specific test
pytest test/test_cache_latency.py::TestCacheLatency::test_cache_hit_significantly_faster -v -s
```


