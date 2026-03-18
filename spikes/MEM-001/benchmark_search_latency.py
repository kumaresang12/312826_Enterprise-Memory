"""
Benchmark search latency at different scales and with different index types.
"""
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
import numpy as np
import time
import statistics
from typing import List, Dict
from config import (
    MILVUS_HOST, MILVUS_PORT, VECTOR_DIMENSION, INDEX_TYPE, 
    INDEX_PARAMS, SEARCH_PARAMS
)


def create_benchmark_collection(name: str, vector_dim: int, num_vectors: int):
    """Create a collection for benchmarking."""
    # Drop if exists
    if utility.has_collection(name):
        utility.drop_collection(name)
    
    # Define schema
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=vector_dim)
    ]
    schema = CollectionSchema(fields, f"Benchmark collection: {name}")
    
    collection = Collection(name, schema)
    return collection


def benchmark_search(
    collection: Collection,
    query_vectors: List,
    search_params: Dict,
    num_queries: int = 100
) -> Dict:
    """Benchmark search operations and return latency statistics."""
    latencies = []
    
    print(f"  🔍 Running {num_queries} search queries...")
    
    for i in range(num_queries):
        query_vector = [query_vectors[i % len(query_vectors)]]
        
        start_time = time.time()
        results = collection.search(
            data=query_vector,
            anns_field="vector",
            param=search_params,
            limit=10
        )
        end_time = time.time()
        
        latency_ms = (end_time - start_time) * 1000
        latencies.append(latency_ms)
        
        if (i + 1) % 20 == 0:
            print(f"    Completed {i + 1}/{num_queries} queries...")
    
    stats = {
        "mean": statistics.mean(latencies),
        "median": statistics.median(latencies),
        "p50": statistics.median(latencies),
        "p95": np.percentile(latencies, 95),
        "p99": np.percentile(latencies, 99),
        "min": min(latencies),
        "max": max(latencies),
        "stddev": statistics.stdev(latencies) if len(latencies) > 1 else 0
    }
    
    return stats


def run_benchmark():
    """Run comprehensive search latency benchmarks."""
    print("=" * 60)
    print("Search Latency Benchmark")
    print("=" * 60)
    
    try:
        # Connect
        connections.connect(alias="default", host=MILVUS_HOST, port=MILVUS_PORT)
        print(f"✅ Connected to Milvus")
        
        # Test different scales
        scales = [
            {"name": "small", "vectors": 10_000},
            {"name": "medium", "vectors": 100_000},
            {"name": "large", "vectors": 1_000_000},
        ]
        
        # Test different index types
        index_configs = [
            {"type": "FLAT", "params": {}, "search_params": {"metric_type": "L2", "params": {}}},
            {"type": "IVF_FLAT", "params": {"nlist": 1024}, "search_params": {"metric_type": "L2", "params": {"nprobe": 10}}},
            {"type": "HNSW", "params": {"M": 16, "efConstruction": 200}, "search_params": {"metric_type": "L2", "params": {"ef": 64}}},
        ]
        
        all_results = []
        
        for scale in scales:
            print(f"\n{'='*60}")
            print(f"Scale: {scale['name']} ({scale['vectors']:,} vectors)")
            print(f"{'='*60}")
            
            for index_config in index_configs:
                index_type = index_config["type"]
                collection_name = f"benchmark_{scale['name']}_{index_type.lower()}"
                
                print(f"\n📦 Collection: {collection_name}")
                print(f"   Index Type: {index_type}")
                
                # Create collection
                collection = create_benchmark_collection(
                    collection_name, 
                    VECTOR_DIMENSION, 
                    scale['vectors']
                )
                
                # Generate and insert vectors
                print(f"  📝 Generating {scale['vectors']:,} vectors...")
                vectors = np.random.random((scale['vectors'], VECTOR_DIMENSION)).tolist()
                
                print(f"  💾 Inserting vectors...")
                insert_start = time.time()
                collection.insert([vectors])
                insert_time = time.time() - insert_start
                print(f"  ✅ Inserted in {insert_time:.2f}s")
                
                # Create index
                print(f"  🔍 Creating {index_type} index...")
                index_params = {
                    "metric_type": "L2",
                    "index_type": index_type,
                    "params": index_config["params"]
                }
                index_start = time.time()
                collection.create_index("vector", index_params)
                index_time = time.time() - index_start
                print(f"  ✅ Index created in {index_time:.2f}s")
                
                # Load collection
                print(f"  ⬆️  Loading collection...")
                collection.load()
                
                # Generate query vectors
                num_query_vectors = min(100, scale['vectors'])
                query_vectors = np.random.random((num_query_vectors, VECTOR_DIMENSION)).tolist()
                
                # Benchmark search
                search_stats = benchmark_search(
                    collection,
                    query_vectors,
                    index_config["search_params"],
                    num_queries=100
                )
                
                # Store results
                result = {
                    "scale": scale['name'],
                    "num_vectors": scale['vectors'],
                    "index_type": index_type,
                    "insert_time_sec": insert_time,
                    "index_time_sec": index_time,
                    **{f"search_{k}": v for k, v in search_stats.items()}
                }
                all_results.append(result)
                
                # Print results
                print(f"\n  📊 Search Latency Results:")
                print(f"     Mean:    {search_stats['mean']:.2f} ms")
                print(f"     Median:  {search_stats['median']:.2f} ms")
                print(f"     P95:     {search_stats['p95']:.2f} ms")
                print(f"     P99:     {search_stats['p99']:.2f} ms")
                print(f"     Min:     {search_stats['min']:.2f} ms")
                print(f"     Max:     {search_stats['max']:.2f} ms")
                
                # Cleanup
                utility.drop_collection(collection_name)
                print(f"  🗑️  Cleaned up collection")
        
        # Print summary
        print(f"\n{'='*60}")
        print("Benchmark Summary")
        print(f"{'='*60}")
        print(f"\n{'Scale':<10} {'Index':<12} {'Vectors':<12} {'Mean (ms)':<12} {'P95 (ms)':<12} {'P99 (ms)':<12}")
        print("-" * 70)
        
        for result in all_results:
            print(f"{result['scale']:<10} {result['index_type']:<12} {result['num_vectors']:>12,} "
                  f"{result['search_mean']:>11.2f} {result['search_p95']:>11.2f} {result['search_p99']:>11.2f}")
        
        print(f"\n✅ Benchmark completed!")
        return True
        
    except Exception as e:
        print(f"❌ Benchmark failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        try:
            connections.disconnect("default")
        except:
            pass


if __name__ == "__main__":
    success = run_benchmark()
    exit(0 if success else 1)
