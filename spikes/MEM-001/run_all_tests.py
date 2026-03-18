"""
Run all Milvus spike tests and generate a comprehensive report.
"""
import sys
import time
from datetime import datetime

# Import test modules
from test_connection import test_connection
from test_tenant_isolation import test_collection_isolation
from benchmark_search_latency import run_benchmark
from test_index_rebuild import test_index_rebuild


def run_all_tests():
    """Run all tests and generate a report."""
    print("=" * 80)
    print("Milvus Spike - Comprehensive Test Suite")
    print("=" * 80)
    print(f"Started: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    results = {}
    
    # Test 1: Connection
    print("\n" + "=" * 80)
    print("TEST 1: Connection Test")
    print("=" * 80)
    start_time = time.time()
    results["connection"] = test_connection()
    results["connection_time"] = time.time() - start_time
    
    if not results["connection"]:
        print("\n❌ Connection test failed. Aborting remaining tests.")
        return False
    
    # Test 2: Tenant Isolation
    print("\n" + "=" * 80)
    print("TEST 2: Tenant Isolation Test")
    print("=" * 80)
    start_time = time.time()
    results["tenant_isolation"] = test_collection_isolation()
    results["tenant_isolation_time"] = time.time() - start_time
    
    # Test 3: Search Latency Benchmark
    print("\n" + "=" * 80)
    print("TEST 3: Search Latency Benchmark")
    print("=" * 80)
    start_time = time.time()
    results["benchmark"] = run_benchmark()
    results["benchmark_time"] = time.time() - start_time
    
    # Test 4: Index Rebuild
    print("\n" + "=" * 80)
    print("TEST 4: Index Rebuild Test")
    print("=" * 80)
    start_time = time.time()
    results["index_rebuild"] = test_index_rebuild()
    results["index_rebuild_time"] = time.time() - start_time
    
    # Generate summary report
    print("\n" + "=" * 80)
    print("TEST SUMMARY REPORT")
    print("=" * 80)
    print(f"Completed: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    
    print(f"{'Test':<30} {'Status':<15} {'Duration':<15}")
    print("-" * 60)
    
    test_names = {
        "connection": "Connection Test",
        "tenant_isolation": "Tenant Isolation",
        "benchmark": "Search Latency Benchmark",
        "index_rebuild": "Index Rebuild"
    }
    
    total_time = 0
    all_passed = True
    
    for key, name in test_names.items():
        status = "✅ PASSED" if results.get(key, False) else "❌ FAILED"
        duration = f"{results.get(f'{key}_time', 0):.2f}s"
        print(f"{name:<30} {status:<15} {duration:<15}")
        total_time += results.get(f'{key}_time', 0)
        if not results.get(key, False):
            all_passed = False
    
    print("-" * 60)
    print(f"{'TOTAL':<30} {'':<15} {total_time:.2f}s")
    
    print("\n" + "=" * 80)
    print("ACCEPTANCE CRITERIA STATUS")
    print("=" * 80)
    
    criteria = [
        ("Milvus deployed and operational", results.get("connection", False)),
        ("Tenant isolation strategy validated", results.get("tenant_isolation", False)),
        ("Index rebuild process documented", results.get("index_rebuild", False)),
        ("Resource requirements documented", True),  # Documented in README
    ]
    
    for criterion, status in criteria:
        status_icon = "✅" if status else "❌"
        print(f"{status_icon} {criterion}")
    
    print("\n" + "=" * 80)
    if all_passed:
        print("✅ ALL TESTS PASSED - Spike Complete!")
    else:
        print("❌ SOME TESTS FAILED - Review results above")
    print("=" * 80)
    
    return all_passed


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
