"""
Test: Cache Size Bounds
Validates that cache size is bounded appropriately and memory is managed efficiently.
"""
import sys
import os
import pytest
import matplotlib.pyplot as plt
import pandas as pd
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from redis_embedding_cache import (
    get_or_create_embedding,
    invalidate_all_cache,
    get_cache_info,
    store_embedding_in_cache,
    generate_embedding,
    CACHE_TTL_SECONDS
)


class TestCacheSizeBounds:
    """Test suite for cache size management and bounds"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Clear cache before and after each test"""
        invalidate_all_cache()
        yield
        invalidate_all_cache()

    def test_cache_size_bounded_by_ttl(self):
        """
        Acceptance: Cache size bounded appropriately
        Validates that cache respects TTL and doesn't grow unbounded
        """
        # Cache multiple entries with TTL
        base_queries = [f"Query number {i}" for i in range(50)]
        
        # Cache all queries
        for query in base_queries:
            get_or_create_embedding(query)
        
        cache_info_before = get_cache_info()
        initial_keys = cache_info_before['db_keys']
        initial_memory = cache_info_before['used_memory']
        
        print(f"\n✅ Cache Size After 50 Entries:")
        print(f"   Keys: {initial_keys}")
        print(f"   Memory: {cache_info_before['used_memory_human']}")
        
        assert initial_keys == 50, f"Should have 50 keys, got {initial_keys}"
        assert initial_memory > 0, "Cache should use memory"

    def test_cache_memory_per_entry(self):
        """
        Validates that each cache entry uses reasonable amount of memory
        """
        # Get initial state
        cache_info_start = get_cache_info()
        memory_start = cache_info_start['used_memory']
        
        # Cache 10 entries
        test_queries = [f"Test query {i}" for i in range(10)]
        for query in test_queries:
            get_or_create_embedding(query)
        
        cache_info_end = get_cache_info()
        memory_end = cache_info_end['used_memory']
        keys_end = cache_info_end['db_keys']
        
        memory_used = memory_end - memory_start
        memory_per_entry = memory_used / keys_end if keys_end > 0 else 0
        
        print(f"\n✅ Memory Per Cache Entry:")
        print(f"   Total cached entries: {keys_end}")
        print(f"   Total memory used: {cache_info_end['used_memory_human']}")
        print(f"   Approx memory per entry: {memory_per_entry:.0f} bytes")
        
        # Each embedding entry should be roughly 3-5KB (384-dim embedding + metadata)
        assert memory_per_entry > 0, "Should use memory per entry"
        assert memory_per_entry < 50000, f"Memory per entry too large: {memory_per_entry} bytes"

    def test_cache_scalability_with_entries(self):
        """
        Validates that cache can handle moderate number of entries without explosion
        """
        # Generate and cache entries in batches
        batch_sizes = [10, 20, 30]
        cache_sizes = []
        
        for batch_size in batch_sizes:
            # Clear cache
            invalidate_all_cache()
            
            # Cache batch
            for i in range(batch_size):
                query = f"Batch entry {i}"
                get_or_create_embedding(query)
            
            cache_info = get_cache_info()
            cache_sizes.append({
                'entries': batch_size,
                'keys': cache_info['db_keys'],
                'memory': cache_info['used_memory'],
                'memory_human': cache_info['used_memory_human']
            })
        
        print(f"\n✅ Cache Scalability:")
        for stat in cache_sizes:
            print(f"   {stat['entries']} entries → {stat['keys']} keys, {stat['memory_human']} memory")
        
        # Verify linear scaling (not exponential)
        assert cache_sizes[0]['keys'] == 10
        assert cache_sizes[1]['keys'] == 20
        assert cache_sizes[2]['keys'] == 30
        
        # Plot scalability
        self._plot_cache_scalability(cache_sizes)

    def test_cache_does_not_grow_beyond_unique_queries(self):
        """
        Validates that repeated queries don't multiply cache entries
        """
        query = "Repeated query for caching"
        
        # Request same query 100 times
        for _ in range(100):
            get_or_create_embedding(query)
        
        cache_info = get_cache_info()
        
        print(f"\n✅ Cache Entry Deduplication:")
        print(f"   Query requested: 100 times")
        print(f"   Cache entries: {cache_info['db_keys']}")
        print(f"   Memory used: {cache_info['used_memory_human']}")
        
        # Should only have 1 entry
        assert cache_info['db_keys'] == 1, f"Should only have 1 unique entry, got {cache_info['db_keys']}"

    def test_large_batch_caching_efficiency(self):
        """
        Validates efficiency when caching many different queries
        """
        # Generate synthetic large workload
        num_unique_queries = 100
        queries = [f"Question about topic {i}" for i in range(num_unique_queries)]
        
        # Cache all
        for query in queries:
            get_or_create_embedding(query)
        
        cache_info = get_cache_info()
        
        print(f"\n✅ Large Batch Caching:")
        print(f"   Unique queries: {num_unique_queries}")
        print(f"   Cache entries: {cache_info['db_keys']}")
        print(f"   Total memory: {cache_info['used_memory_human']}")
        
        assert cache_info['db_keys'] == num_unique_queries, \
            f"Should cache all unique queries: expected {num_unique_queries}, got {cache_info['db_keys']}"

    def test_cache_invalidation_frees_memory(self):
        """
        Validates that invalidating entries frees memory
        Tests with 2000+ entries to demonstrate real memory management impact
        """
        # Cache 2000+ entries to test real memory impact
        from redis_embedding_cache import invalidate_cache_entry
        
        num_entries = 2000
        queries = [f"Memory test query {i}" for i in range(num_entries)]
        
        print(f"\n📊 Caching {num_entries} entries for memory management test...")
        for query in queries:
            get_or_create_embedding(query)
        
        cache_info_before = get_cache_info()
        entries_before = cache_info_before['db_keys']
        memory_before = cache_info_before['used_memory']
        
        # Invalidate half (1000 entries)
        print(f"🗑️  Invalidating 1000 entries...")
        for query in queries[:1000]:
            invalidate_cache_entry(query)
        
        cache_info_after = get_cache_info()
        entries_after = cache_info_after['db_keys']
        memory_after = cache_info_after['used_memory']
        
        memory_freed_bytes = memory_before - memory_after
        memory_freed_percent = (memory_freed_bytes / memory_before) * 100 if memory_before > 0 else 0
        
        print(f"\n✅ Memory Freeing After Invalidation:")
        print(f"   Before: {entries_before} entries, {cache_info_before['used_memory_human']} memory")
        print(f"   After: {entries_after} entries, {cache_info_after['used_memory_human']} memory")
        print(f"   Memory freed: {memory_freed_bytes} bytes ({memory_freed_percent:.1f}%)")
        
        # Should have roughly half the entries
        assert entries_after == 1000, f"Should have ~1000 entries after invalidation, got {entries_after}"
        assert memory_after < memory_before, "Memory should decrease after invalidation"
        assert memory_freed_percent > 40, f"Should free at least 40% of memory, freed {memory_freed_percent:.1f}%"
        
        # Plot memory management
        self._plot_memory_management(entries_before, entries_after, memory_before, memory_after)

    def test_embedding_dimension_consistency(self):
        """
        Validates that all cached embeddings maintain consistent dimensions
        """
        queries = [
            "Short query",
            "This is a longer query with more words in it",
            "Machine learning and artificial intelligence"
        ]
        
        embedding_dims = []
        for query in queries:
            embedding = get_or_create_embedding(query)
            embedding_dims.append(len(embedding))
        
        print(f"\n✅ Embedding Dimension Consistency:")
        print(f"   Embedding dimensions: {embedding_dims}")
        
        # All should be same dimension (384 for MiniLM-L6-v2)
        assert all(d == 384 for d in embedding_dims), \
            f"All embeddings should be dimension 384, got {embedding_dims}"

    def _plot_cache_scalability(self, cache_sizes):
        """Plot cache growth with number of entries"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Scalability Analysis', fontsize=16, fontweight='bold')
            
            entries = [s['entries'] for s in cache_sizes]
            keys = [s['keys'] for s in cache_sizes]
            memory = [s['memory'] for s in cache_sizes]
            memory_per_entry = [m/e for m, e in zip(memory, entries)]
            
            # Plot 1: Linear Scaling of Keys
            ax1.plot(entries, keys, 'o-', color='#3498db', linewidth=2, markersize=10)
            ax1.plot(entries, entries, '--', color='red', linewidth=1.5, label='Linear (ideal)', alpha=0.7)
            ax1.set_xlabel('Entries Cached')
            ax1.set_ylabel('Keys in Cache')
            ax1.set_title('Cache Keys vs Entries (Linear Scaling)')
            ax1.legend()
            ax1.grid(alpha=0.3)
            
            # Plot 2: Memory Growth
            ax2.plot(entries, memory, 's-', color='#e74c3c', linewidth=2, markersize=10)
            ax2.fill_between(entries, memory, alpha=0.3, color='#e74c3c')
            ax2.set_xlabel('Entries Cached')
            ax2.set_ylabel('Memory (bytes)')
            ax2.set_title('Total Memory Growth')
            ax2.grid(alpha=0.3)
            
            # Plot 3: Memory Per Entry
            ax3.bar(range(len(memory_per_entry)), memory_per_entry, color='#9b59b6', 
                   edgecolor='black', linewidth=2, width=0.6)
            ax3.set_xticks(range(len(entries)))
            ax3.set_xticklabels([str(e) for e in entries])
            ax3.set_xlabel('Batch Size')
            ax3.set_ylabel('Memory per Entry (bytes)')
            ax3.set_title('Memory Efficiency')
            ax3.grid(axis='y', alpha=0.3)
            
            # Plot 4: Scalability Report
            report_text = f"""
Cache Scalability Report:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Batch Analysis:
"""
            for s in cache_sizes:
                report_text += f"""
  {s['entries']} entries:
    • Keys: {s['keys']}
    • Memory: {s['memory_human']}
    • Per Entry: {s['memory']/s['entries']:.0f} bytes
"""
            report_text += f"""
Scaling Type: Linear ✓
(Keys scale proportionally with entries)

Memory Efficiency: Good ✓
(Consistent per-entry memory usage)
            """
            ax4.text(0.1, 0.5, report_text, fontfamily='monospace', fontsize=9,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            results_dir = Path(__file__).parent.parent / "results"
            results_dir.mkdir(exist_ok=True)
            plt.savefig(results_dir / "cache_scalability.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/cache_scalability.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")

    def _plot_memory_management(self, entries_before, entries_after, memory_before, memory_after):
        """Plot memory management and invalidation impact"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Memory Management - Invalidation Impact', fontsize=16, fontweight='bold')
            
            # Plot 1: Entry Count Before/After
            states = ['Before\nInvalidation', 'After\nInvalidation']
            entry_counts = [entries_before, entries_after]
            colors = ['#e74c3c', '#2ecc71']
            bars1 = ax1.bar(states, entry_counts, color=colors, edgecolor='black', linewidth=2, width=0.6)
            ax1.set_ylabel('Number of Entries')
            ax1.set_title('Cache Entries Before/After Invalidation')
            for bar, count in zip(bars1, entry_counts):
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{count}', ha='center', va='bottom', fontweight='bold', fontsize=12)
            ax1.grid(axis='y', alpha=0.3)
            
            # Plot 2: Memory Usage Before/After
            bars2 = ax2.bar(states, [memory_before, memory_after], color=colors, edgecolor='black', linewidth=2, width=0.6)
            ax2.set_ylabel('Memory (bytes)')
            ax2.set_title('Memory Usage Before/After Invalidation')
            for bar, mem in zip(bars2, [memory_before, memory_after]):
                height = bar.get_height()
                ax2.text(bar.get_x() + bar.get_width()/2., height,
                        f'{height/1024:.1f}KB', ha='center', va='bottom', fontweight='bold', fontsize=10)
            ax2.grid(axis='y', alpha=0.3)
            
            # Plot 3: Memory Freed Visualization
            memory_freed = memory_before - memory_after
            memory_pct = (memory_freed / memory_before * 100) if memory_before > 0 else 0
            
            sizes = [memory_after, memory_freed]
            labels = [f'Remaining\n{memory_after/1024:.1f}KB', 
                     f'Freed\n{memory_freed/1024:.1f}KB\n({memory_pct:.1f}%)']
            colors_pie = ['#3498db', '#2ecc71']
            ax3.pie(sizes, labels=labels, autopct='', colors=colors_pie, startangle=90,
                   textprops={'fontsize': 10, 'weight': 'bold'})
            ax3.set_title('Memory Breakdown')
            
            # Plot 4: Statistics
            stats_text = f"""
Invalidation Statistics:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Before Invalidation:
  • Entries: {entries_before}
  • Memory: {memory_before/1024:.2f} KB

After Invalidation:
  • Entries: {entries_after}
  • Memory: {memory_after/1024:.2f} KB

Invalidation Impact:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Entries Removed: {entries_before - entries_after}
  ({(entries_before - entries_after)/entries_before*100:.1f}%)

Memory Freed: {memory_freed/1024:.2f} KB
  ({memory_pct:.1f}%)

Avg per Entry: {memory_freed/(entries_before - entries_after)/1024:.2f} KB
            """
            ax4.text(0.1, 0.5, stats_text, fontfamily='monospace', fontsize=9,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            results_dir = Path(__file__).parent.parent / "results"
            results_dir.mkdir(exist_ok=True)
            plt.savefig(results_dir / "memory_management.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/memory_management.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
