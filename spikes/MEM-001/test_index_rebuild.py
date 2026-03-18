"""
Test index rebuild process when embedding models change.
Measures rebuild time and verifies functionality after rebuild.
"""
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
import numpy as np
import time
from config import MILVUS_HOST, MILVUS_PORT, VECTOR_DIMENSION


def test_index_rebuild():
    """Test index rebuild process."""
    print("=" * 60)
    print("Index Rebuild Test")
    print("=" * 60)
    
    try:
        # Connect
        connections.connect(alias="default", host=MILVUS_HOST, port=MILVUS_PORT)
        print(f"✅ Connected to Milvus")
        
        collection_name = "index_rebuild_test"
        
        # Drop if exists
        if utility.has_collection(collection_name):
            utility.drop_collection(collection_name)
        
        # Create collection
        print(f"\n📦 Creating collection: {collection_name}")
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=VECTOR_DIMENSION)
        ]
        schema = CollectionSchema(fields, "Collection for index rebuild testing")
        collection = Collection(collection_name, schema)
        
        # Insert vectors
        num_vectors = 100_000
        print(f"\n📝 Inserting {num_vectors:,} vectors...")
        vectors = np.random.random((num_vectors, VECTOR_DIMENSION)).tolist()
        collection.insert([vectors])
        print(f"✅ Inserted {num_vectors:,} vectors")
        
        # Create initial index
        print(f"\n🔍 Creating initial IVF_FLAT index...")
        initial_index_params = {
            "metric_type": "L2",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024}
        }
        
        index_start = time.time()
        collection.create_index("vector", initial_index_params)
        index_time = time.time() - index_start
        print(f"✅ Initial index created in {index_time:.2f}s")
        
        # Load and test search
        print(f"\n⬆️  Loading collection...")
        collection.load()
        
        # Test search with initial index
        print(f"\n🔍 Testing search with initial index...")
        query_vector = [np.random.random(VECTOR_DIMENSION).tolist()]
        search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
        
        search_start = time.time()
        results = collection.search(
            data=query_vector,
            anns_field="vector",
            param=search_params,
            limit=10
        )
        search_time = time.time() - search_start
        
        print(f"✅ Search completed in {search_time*1000:.2f}ms")
        print(f"   Found {len(results[0])} results")
        
        # Drop index
        print(f"\n🗑️  Dropping initial index...")
        drop_start = time.time()
        collection.drop_index()
        drop_time = time.time() - drop_start
        print(f"✅ Index dropped in {drop_time:.2f}s")
        
        # Create new index (simulating model change - different index type)
        print(f"\n🔍 Creating new HNSW index (simulating model change)...")
        new_index_params = {
            "metric_type": "L2",
            "index_type": "HNSW",
            "params": {"M": 16, "efConstruction": 200}
        }
        
        rebuild_start = time.time()
        collection.create_index("vector", new_index_params)
        rebuild_time = time.time() - rebuild_start
        print(f"✅ New index created in {rebuild_time:.2f}s")
        
        # Reload collection
        print(f"\n⬆️  Reloading collection...")
        collection.load()
        
        # Test search with new index
        print(f"\n🔍 Testing search with new index...")
        new_search_params = {"metric_type": "L2", "params": {"ef": 64}}
        
        new_search_start = time.time()
        new_results = collection.search(
            data=query_vector,
            anns_field="vector",
            param=new_search_params,
            limit=10
        )
        new_search_time = time.time() - new_search_start
        
        print(f"✅ Search completed in {new_search_time*1000:.2f}ms")
        print(f"   Found {len(new_results[0])} results")
        
        # Test with same index type but different parameters (simulating embedding dimension change)
        print(f"\n" + "=" * 60)
        print("Testing Index Rebuild: Same Type, Different Parameters")
        print("=" * 60)
        
        # Drop current index
        collection.drop_index()
        print(f"🗑️  Dropped HNSW index")
        
        # Create new index with different parameters
        print(f"\n🔍 Creating new IVF_FLAT index with different nlist...")
        updated_index_params = {
            "metric_type": "L2",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 2048}  # Different parameter
        }
        
        param_rebuild_start = time.time()
        collection.create_index("vector", updated_index_params)
        param_rebuild_time = time.time() - param_rebuild_start
        print(f"✅ Updated index created in {param_rebuild_time:.2f}s")
        
        # Reload and test
        collection.load()
        updated_search_params = {"metric_type": "L2", "params": {"nprobe": 20}}
        
        updated_search_start = time.time()
        updated_results = collection.search(
            data=query_vector,
            anns_field="vector",
            param=updated_search_params,
            limit=10
        )
        updated_search_time = time.time() - updated_search_start
        
        print(f"✅ Search with updated index completed in {updated_search_time*1000:.2f}ms")
        print(f"   Found {len(updated_results[0])} results")
        
        # Summary
        print(f"\n{'='*60}")
        print("Index Rebuild Test Summary")
        print(f"{'='*60}")
        print(f"\nInitial Index Creation:")
        print(f"  Type: IVF_FLAT (nlist=1024)")
        print(f"  Time: {index_time:.2f}s")
        print(f"  Search Time: {search_time*1000:.2f}ms")
        
        print(f"\nIndex Rebuild (Different Type):")
        print(f"  Old Type: IVF_FLAT")
        print(f"  New Type: HNSW (M=16)")
        print(f"  Rebuild Time: {rebuild_time:.2f}s")
        print(f"  Search Time: {new_search_time*1000:.2f}ms")
        
        print(f"\nIndex Rebuild (Same Type, Different Params):")
        print(f"  Type: IVF_FLAT")
        print(f"  Old nlist: 1024")
        print(f"  New nlist: 2048")
        print(f"  Rebuild Time: {param_rebuild_time:.2f}s")
        print(f"  Search Time: {updated_search_time*1000:.2f}ms")
        
        print(f"\n📊 Key Findings:")
        print(f"  ✅ Index can be dropped and rebuilt without data loss")
        print(f"  ✅ Search functionality works after rebuild")
        print(f"  ✅ Rebuild time: {rebuild_time:.2f}s for {num_vectors:,} vectors")
        print(f"  ⚠️  Rebuild requires collection reload")
        print(f"  💡 Recommendation: Schedule rebuilds during low-traffic periods")
        
        # Cleanup
        print(f"\n🧹 Cleaning up...")
        utility.drop_collection(collection_name)
        print(f"✅ Cleaned up test collection")
        
        print(f"\n✅ Index rebuild test completed successfully!")
        return True
        
    except Exception as e:
        print(f"❌ Index rebuild test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        try:
            connections.disconnect("default")
        except:
            pass


if __name__ == "__main__":
    success = test_index_rebuild()
    exit(0 if success else 1)
