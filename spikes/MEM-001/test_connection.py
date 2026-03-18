"""
Test basic Milvus connection and verify deployment is operational.
"""
from pymilvus import connections, utility
from config import MILVUS_HOST, MILVUS_PORT


def test_connection():
    """Test connection to Milvus and verify it's operational."""
    print(f"Connecting to Milvus at {MILVUS_HOST}:{MILVUS_PORT}...")
    
    try:
        # Connect to Milvus
        connections.connect(
            alias="default",
            host=MILVUS_HOST,
            port=MILVUS_PORT
        )
        
        print("✅ Successfully connected to Milvus")
        
        # List existing collections
        collections = utility.list_collections()
        print(f"📋 Existing collections: {collections}")
        
        # Get Milvus version
        version = utility.get_server_version()
        print(f"🔢 Milvus version: {version}")
        
        # Test basic operations
        print("\n🧪 Testing basic operations...")
        
        # Create a test collection
        from pymilvus import Collection, FieldSchema, CollectionSchema, DataType
        
        test_collection_name = "test_connection_collection"
        
        # Drop if exists
        if utility.has_collection(test_collection_name):
            utility.drop_collection(test_collection_name)
            print(f"🗑️  Dropped existing collection: {test_collection_name}")
        
        # Define schema
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=128)
        ]
        schema = CollectionSchema(fields, "Test collection for connection verification")
        
        # Create collection
        collection = Collection(test_collection_name, schema)
        print(f"✅ Created test collection: {test_collection_name}")
        
        # Insert test data
        import numpy as np
        vectors = np.random.random((10, 128)).tolist()
        collection.insert([vectors])
        print("✅ Inserted test vectors")
        
        # Create index
        index_params = {
            "metric_type": "L2",
            "index_type": "FLAT"
        }
        collection.create_index("vector", index_params)
        print("✅ Created index")
        
        # Load collection
        collection.load()
        print("✅ Loaded collection")
        
        # Perform search
        search_vectors = [vectors[0]]
        search_params = {"metric_type": "L2", "params": {}}
        results = collection.search(
            data=search_vectors,
            anns_field="vector",
            param=search_params,
            limit=5
        )
        print(f"✅ Search completed: {len(results[0])} results")
        
        # Cleanup
        utility.drop_collection(test_collection_name)
        print(f"🗑️  Cleaned up test collection")
        
        print("\n✅ All connection tests passed!")
        return True
        
    except Exception as e:
        print(f"❌ Connection test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        # Disconnect
        try:
            connections.disconnect("default")
            print("🔌 Disconnected from Milvus")
        except:
            pass


if __name__ == "__main__":
    success = test_connection()
    exit(0 if success else 1)
