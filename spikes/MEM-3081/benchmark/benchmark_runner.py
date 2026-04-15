"""
Benchmark runner for MEM-3081 spike.

Compares Neo4j graph traversal vs Mem0+Milvus semantic retrieval.
"""

import os
import sys
from typing import List, Tuple
from dotenv import load_dotenv
from datetime import datetime

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from neo4j_impl.graph_service import Neo4jGraphService
from neo4j_impl.data_loader import load_all as load_neo4j_data
from neo4j_impl.queries import (
    find_capabilities_under_workstream,
    find_constraints_for_node,
    trace_artifact_lineage,
    traverse_related_context,
    find_intersection_queries,
)

from mem0_impl.memory_service import MemoryService, validate_mem0_ready
from mem0_impl.data_loader import load_all as load_mem0_data
from mem0_impl.queries import search_context

# Load environment variables
load_dotenv()


class TeeOutput:
    """Write output to both console and file."""
    def __init__(self, filename):
        self.terminal = sys.stdout
        self.log = open(filename, 'w', encoding='utf-8')

    def write(self, message):
        self.terminal.write(message)
        self.log.write(message)

    def flush(self):
        self.terminal.flush()
        self.log.flush()
    
    def isatty(self):
        """Return False to indicate this is not a terminal."""
        return False

    def close(self):
        self.log.close()


def format_results(results: List, max_items: int = 3) -> str:
    """Format results for display."""
    if not results:
        return "[]"
    displayed = results[:max_items]
    names = []
    for r in displayed:
        if isinstance(r, dict):
            if "name" in r:
                names.append(r["name"])
            elif "text" in r:
                names.append(r["text"][:50])
        else:
            names.append(str(r)[:50])
    suffix = f"... (+{len(results) - max_items} more)" if len(results) > max_items else ""
    return "[" + ", ".join(names) + suffix + "]"


def run_benchmark():
    """Run complete benchmark comparing both systems."""

    # Setup output file
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(os.path.dirname(__file__), f"benchmark_results_{timestamp}.txt")
    
    # Redirect output to both console and file
    tee = TeeOutput(output_file)
    sys.stdout = tee

    try:
        print("\n" + "=" * 80)
        print("MEM-3081 SPIKE: NEO4J VS MEM0+MILVUS FOR CONTEXT FRAME STORAGE")
        print("=" * 80)
        print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"Results saved to: {output_file}")
        print("=" * 80)

        # Initialize Neo4j
        print("\n🔧 Initializing Neo4j...")
        neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        neo4j_password = os.getenv("NEO4J_PASSWORD", "spike3081")

        try:
            neo4j_service = Neo4jGraphService(neo4j_uri, neo4j_user, neo4j_password)
            load_neo4j_data(neo4j_service)
            neo4j_ready = True
        except Exception as e:
            print(f"❌ Neo4j initialization failed: {e}")
            neo4j_ready = False

        # Initialize Mem0 with HuggingFace (only free option Mem0 supports)
        print("\n🔧 Initializing Mem0+Milvus with HuggingFace embeddings...")
        milvus_url = os.getenv("MILVUS_URL", "http://localhost:19530")
        milvus_token = os.getenv("MILVUS_TOKEN", "milvus-enterprise-memory-token-2026")
        collection_name = os.getenv("MILVUS_COLLECTION_MEM0", "context_frames_3081_mem0")

        try:
            mem0_service = MemoryService(
                milvus_url=milvus_url,
                milvus_token=milvus_token,
                collection_name=collection_name,
            )
            
            # Validate Mem0 is ready (not in mock mode)
            if not validate_mem0_ready(mem0_service):
                raise RuntimeError("Mem0 validation failed - service not ready or in mock mode")
            
            print("✓ Mem0 validation passed - ready for operations")
            
            # Load data
            load_mem0_data(mem0_service)
            mem0_ready = True
            
        except Exception as e:
            print(f"❌ Mem0 initialization failed: {e}")
            print(f"❌ Mem0 benchmarks will be skipped")
            mem0_ready = False
            mem0_service = None

        if not (neo4j_ready or mem0_ready):
            print("\n❌ Failed to initialize both services. Exiting.")
            sys.exit(1)

        # Define test queries
        test_queries = [
            {
                "name": "Find capabilities in Workstream",
                "neo4j_fn": lambda: find_capabilities_under_workstream(
                    neo4j_service, "Core Systems Modernization"
                ),
                "mem0_query": "core systems modernization capabilities",
            },
            {
                "name": "Find constraints affecting a capability",
                "neo4j_fn": lambda: find_constraints_for_node(neo4j_service, "FNOL Automation"),
                "mem0_query": "constraints on claims processing",
            },
            {
                "name": "Trace artifact lineage",
                "neo4j_fn": lambda: trace_artifact_lineage(
                    neo4j_service, "3-Wave Modernization Roadmap"
                ),
                "mem0_query": "modernization roadmap sources",
            },
            {
                "name": "Traverse related context",
                "neo4j_fn": lambda: traverse_related_context(
                    neo4j_service, "Digital Insurance Transformation"
                ),
                "mem0_query": "insurance transformation context",
            },
            {
                "name": "Find high-impact capabilities",
                "neo4j_fn": lambda: find_intersection_queries(neo4j_service),
                "mem0_query": "claims processing decisions and constraints",
            },
        ]

        # Run benchmarks
        neo4j_results = []
        mem0_results = []

        print("\n" + "=" * 80)
        print("BENCHMARK RESULTS")
        print("=" * 80)

        for i, test in enumerate(test_queries, 1):
            print(f"\n{'─' * 80}")
            print(f"Query {i}: {test['name']}")
            print(f"{'─' * 80}")

            # Neo4j benchmark
            neo4j_time = None
            neo4j_count = 0
            if neo4j_ready:
                try:
                    results, elapsed = test["neo4j_fn"]()
                    neo4j_time = elapsed
                    neo4j_count = len(results)
                    neo4j_results.append((test["name"], elapsed, neo4j_count))
                    print(
                        f"✓ Neo4j:        {elapsed:8.2f} ms | {neo4j_count:2d} results | {format_results(results)}"
                    )
                except Exception as e:
                    print(f"✗ Neo4j Error:  {str(e)[:60]}")
            else:
                print(f"⊘ Neo4j:        Skipped (not initialized)")

            # Mem0 benchmark
            mem0_time = None
            mem0_count = 0
            if mem0_ready:
                try:
                    results, elapsed = search_context(mem0_service, test["mem0_query"])
                    mem0_time = elapsed
                    mem0_count = len(results)
                    mem0_results.append((test["name"], elapsed, mem0_count))
                    print(
                        f"✓ Mem0+Milvus: {elapsed:8.2f} ms | {mem0_count:2d} results | {format_results(results)}"
                    )
                except Exception as e:
                    print(f"✗ Mem0 Error:   {str(e)[:60]}")
            else:
                print(f"⊘ Mem0+Milvus: Skipped (not initialized)")

            # Comparison
            if neo4j_time and mem0_time:
                ratio = neo4j_time / mem0_time
                faster = "Neo4j" if ratio > 1 else "Mem0"
                print(f"\n  📊 {faster} is {abs(ratio - 1) * 100:.0f}% faster")

        # Summary
        print("\n" + "=" * 80)
        print("SUMMARY & ANALYSIS")
        print("=" * 80)

        if neo4j_results:
            avg_neo4j = sum(t[1] for t in neo4j_results) / len(neo4j_results)
            print(f"\n📊 Neo4j Performance:")
            print(f"   Average latency: {avg_neo4j:.2f} ms")
            print(f"   Queries run: {len(neo4j_results)}")
            print(f"   Strengths: Graph traversal, relationship queries, lineage tracing")
            print(f"   Weakness: No semantic understanding")

        if mem0_results:
            avg_mem0 = sum(t[1] for t in mem0_results) / len(mem0_results)
            print(f"\n📊 Mem0+Milvus Performance:")
            print(f"   Average latency: {avg_mem0:.2f} ms")
            print(f"   Queries run: {len(mem0_results)}")
            print(f"   Strengths: Semantic similarity, flexible querying")
            print(f"   Weakness: No relationship understanding")

        print("\n" + "=" * 80)
        print("RECOMMENDATIONS")
        print("=" * 80)

        print("""
✓ Use Neo4j when you need:
  - Relationship traversal (find all nodes connected via specific paths)
  - Lineage tracing (artifact → source dependencies)
  - Constraint analysis (which limitations affect what nodes?)
  - Complex intersection queries (capabilities with both decisions AND constraints)

✓ Use Mem0+Milvus when you need:
  - Semantic similarity search ("find context related to user input")
  - Flexible natural language queries (no need to know exact relationships)
  - Intent-based retrieval (understanding meaning vs structure)

⚠ Consider Hybrid when you need:
  - Both relationship-based AND semantic retrieval
  - Primary graph storage (Neo4j) + semantic indexing layer (Mem0+Milvus)
  - Trade-off: Higher operational complexity for broader query capability
        """)

        # Cleanup
        if neo4j_ready:
            neo4j_service.close()
        print("\n✓ Benchmark complete")
        print(f"✓ Results saved to: {output_file}")
    
    finally:
        # Restore stdout and close file
        sys.stdout = tee.terminal
        tee.close()
        print(f"\n✓ Benchmark results saved to: {output_file}")


if __name__ == "__main__":
    run_benchmark()
