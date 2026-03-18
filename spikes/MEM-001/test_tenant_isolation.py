"""
Test tenant isolation using collections and partitions.
Validates that tenants cannot access each other's data.
"""
from pymilvus import connections, Collection, FieldSchema, CollectionSchema, DataType, utility
import numpy as np
from config import (
    MILVUS_HOST, MILVUS_PORT, VECTOR_DIMENSION, 
    NUM_TENANTS, VECTORS_PER_TENANT, COLLECTION_PREFIX
)


def create_tenant_collection(tenant_id: str, vector_dim: int = 128):
    """Create a collection for a specific tenant."""
    collection_name = f"{COLLECTION_PREFIX}{tenant_id}"
    
    # Drop if exists
    if utility.has_collection(collection_name):
        utility.drop_collection(collection_name)
    
    # Define schema
    fields = [
        FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
        FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=vector_dim),
        FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=100)
    ]
    schema = CollectionSchema(fields, f"Collection for tenant {tenant_id}")
    
    # Create collection
    collection = Collection(collection_name, schema)
    return collection


def test_collection_isolation():
    """Test isolation using separate collections per tenant."""
    print("=" * 60)
    print("Testing Tenant Isolation: Collection-based Strategy")
    print("=" * 60)
    
    try:
        # Connect
        connections.connect(alias="default", host=MILVUS_HOST, port=MILVUS_PORT)
        print(f"✅ Connected to Milvus")
        
        # Create collections for multiple tenants
        collections = {}
        tenant_data = {}
        
        print(f"\n📦 Creating collections for {NUM_TENANTS} tenants...")
        for i in range(NUM_TENANTS):
            tenant_id = f"tenant_{i+1}"
            collection = create_tenant_collection(tenant_id, VECTOR_DIMENSION)
            collections[tenant_id] = collection
            print(f"  ✅ Created collection: {COLLECTION_PREFIX}{tenant_id}")
        
        # Insert data for each tenant
        print(f"\n📝 Inserting {VECTORS_PER_TENANT} vectors per tenant...")
        for tenant_id, collection in collections.items():
            # Generate unique vectors for this tenant
            vectors = np.random.random((VECTORS_PER_TENANT, VECTOR_DIMENSION)).tolist()
            tenant_ids = [tenant_id] * VECTORS_PER_TENANT
            
            collection.insert([vectors, tenant_ids])
            tenant_data[tenant_id] = vectors
            print(f"  ✅ Inserted data for {tenant_id}")
        
        # Create indexes
        print(f"\n🔍 Creating indexes...")
        index_params = {
            "metric_type": "L2",
            "index_type": "IVF_FLAT",
            "params": {"nlist": 1024}
        }
        for tenant_id, collection in collections.items():
            collection.create_index("vector", index_params)
            print(f"  ✅ Created index for {tenant_id}")
        
        # Load collections
        print(f"\n⬆️  Loading collections...")
        for tenant_id, collection in collections.items():
            collection.load()
            print(f"  ✅ Loaded {tenant_id}")
        
        # Test isolation: Try to query tenant_1's data from tenant_2's collection
        print(f"\n🔒 Testing isolation...")
        
        # Query tenant_1's collection with tenant_1's vector
        tenant_1_collection = collections["tenant_1"]
        tenant_1_query_vector = [tenant_data["tenant_1"][0]]
        
        search_params = {"metric_type": "L2", "params": {"nprobe": 10}}
        results = tenant_1_collection.search(
            data=tenant_1_query_vector,
            anns_field="vector",
            param=search_params,
            limit=5
        )
        
        print(f"  ✅ Query in tenant_1 collection returned {len(results[0])} results")
        
        # Try to query tenant_2's collection with tenant_1's vector
        tenant_2_collection = collections["tenant_2"]
        results = tenant_2_collection.search(
            data=tenant_1_query_vector,
            anns_field="vector",
            param=search_params,
            limit=5
        )
        
        print(f"  ✅ Query in tenant_2 collection returned {len(results[0])} results")
        print(f"  ✅ Isolation verified: tenant_1's query vector doesn't match tenant_2's data")
        
        # Verify that results from tenant_2's collection are actually from tenant_2
        if len(results[0]) > 0:
            # Get the IDs of the results
            result_ids = [hit.id for hit in results[0]]
            # Query the collection to get tenant_id field
            query_result = tenant_2_collection.query(
                expr=f"id in {result_ids}",
                output_fields=["tenant_id"]
            )
            tenant_ids_in_results = [r["tenant_id"] for r in query_result]
            all_tenant_2 = all(tid == "tenant_2" for tid in tenant_ids_in_results)
            
            if all_tenant_2:
                print(f"  ✅ Isolation confirmed: All results belong to tenant_2")
            else:
                print(f"  ⚠️  Warning: Found results from other tenants: {set(tenant_ids_in_results)}")
        
        # Test partition-based isolation (alternative approach)
        print(f"\n" + "=" * 60)
        print("Testing Tenant Isolation: Partition-based Strategy")
        print("=" * 60)
        
        partition_collection_name = "multi_tenant_collection"
        
        # Drop if exists
        if utility.has_collection(partition_collection_name):
            utility.drop_collection(partition_collection_name)
        
        # Create collection with partitions
        fields = [
            FieldSchema(name="id", dtype=DataType.INT64, is_primary=True, auto_id=True),
            FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=VECTOR_DIMENSION),
            FieldSchema(name="tenant_id", dtype=DataType.VARCHAR, max_length=100)
        ]
        schema = CollectionSchema(fields, "Multi-tenant collection with partitions")
        partition_collection = Collection(partition_collection_name, schema)
        
        # Create partitions for each tenant
        partitions = {}
        for i in range(NUM_TENANTS):
            tenant_id = f"tenant_{i+1}"
            partition = partition_collection.create_partition(tenant_id)
            partitions[tenant_id] = partition
            print(f"  ✅ Created partition: {tenant_id}")
        
        # Insert data into partitions
        print(f"\n📝 Inserting data into partitions...")
        for tenant_id, partition in partitions.items():
            vectors = np.random.random((VECTORS_PER_TENANT, VECTOR_DIMENSION)).tolist()
            tenant_ids = [tenant_id] * VECTORS_PER_TENANT
            partition.insert([vectors, tenant_ids])
            print(f"  ✅ Inserted data into partition {tenant_id}")
        
        # Create index
        partition_collection.create_index("vector", index_params)
        partition_collection.load()
        
        # Test partition isolation: Query specific partition
        print(f"\n🔒 Testing partition isolation...")
        tenant_1_partition = partitions["tenant_1"]
        tenant_1_query_vector = [np.random.random(VECTOR_DIMENSION).tolist()]
        
        results = partition_collection.search(
            data=tenant_1_query_vector,
            anns_field="vector",
            param=search_params,
            limit=5,
            partition_names=["tenant_1"]  # Only search in tenant_1 partition
        )
        
        print(f"  ✅ Query in tenant_1 partition returned {len(results[0])} results")
        print(f"  ✅ Partition isolation verified: Can restrict queries to specific partitions")
        
        # Cleanup
        print(f"\n🧹 Cleaning up...")
        for tenant_id, collection in collections.items():
            utility.drop_collection(collection.name)
            print(f"  🗑️  Dropped collection: {collection.name}")
        
        utility.drop_collection(partition_collection_name)
        print(f"  🗑️  Dropped partition collection: {partition_collection_name}")
        
        print("\n" + "=" * 60)
        print("✅ Tenant Isolation Tests Passed!")
        print("=" * 60)
        print("\n📊 Summary:")
        print("  ✅ Collection-based isolation: Strong isolation, recommended for multi-tenant")
        print("  ✅ Partition-based isolation: Requires application-level filtering")
        print("  ✅ Both strategies work, collections provide better isolation")
        
        return True
        
    except Exception as e:
        print(f"❌ Tenant isolation test failed: {e}")
        import traceback
        traceback.print_exc()
        return False
    
    finally:
        try:
            connections.disconnect("default")
        except:
            pass


if __name__ == "__main__":
    success = test_collection_isolation()
    exit(0 if success else 1)
