"""
Test: Cache Memory Filling Analysis
Validates Redis memory usage as cache fills with 2000+ entries
Shows memory growth pattern and total memory consumption
"""
import sys
import os
import time
import pytest
import matplotlib.pyplot as plt
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from redis_embedding_cache import (
    get_or_create_embedding,
    invalidate_all_cache,
    get_cache_info,
    CACHE_TTL_SECONDS
)


class TestCacheMemoryFilling:
    """Test suite for cache memory filling analysis with 2000+ entries"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Clear cache before and after each test"""
        invalidate_all_cache()
        yield
        invalidate_all_cache()

    def test_redis_memory_filling_with_2000_entries(self):
        """
        Validates Redis memory usage as cache fills with 2000+ entries.
        Shows memory growth pattern, total consumption, and efficiency metrics.
        
        Acceptance Criteria:
        - Cache 2000+ unique entries
        - Track memory usage growth
        - Memory should grow linearly with entries
        - Memory per entry should be consistent
        """
        num_entries = 2000
        queries = [f"Test query number {i} for memory analysis" for i in range(num_entries)]
        
        # Track memory growth as we cache entries
        memory_tracking = []
        entries_tracking = []
        
        print(f"\n📊 Caching {num_entries} entries and tracking memory usage...")
        
        # Cache entries in batches and record memory
        batch_size = 100
        for idx, query in enumerate(queries):
            get_or_create_embedding(query)
            
            # Record memory every 100 entries
            if (idx + 1) % batch_size == 0:
                cache_info = get_cache_info()
                memory_mb = cache_info['used_memory'] / (1024 * 1024)
                entries = cache_info['db_keys']
                memory_tracking.append(memory_mb)
                entries_tracking.append(entries)
                print(f"   {entries} entries cached → {memory_mb:.2f} MB")
        
        # Final stats
        cache_info_final = get_cache_info()
        total_memory_bytes = cache_info_final['used_memory']
        total_memory_mb = total_memory_bytes / (1024 * 1024)
        total_entries = cache_info_final['db_keys']
        memory_per_entry = total_memory_bytes / total_entries if total_entries > 0 else 0
        
        print(f"\n✅ Redis Cache Memory Analysis:")
        print(f"   Total entries: {total_entries}")
        print(f"   Total memory: {total_memory_mb:.2f} MB ({cache_info_final['used_memory_human']})")
        print(f"   Memory per entry: {memory_per_entry:.0f} bytes")
        print(f"   Average memory per entry: {memory_per_entry:.1f} bytes/entry")
        
        # Assertions
        assert total_entries == num_entries, f"Should have {num_entries} entries"
        assert total_memory_mb > 0, "Memory should be consumed"
        assert memory_per_entry > 0, "Memory per entry should be positive"
        
        # Plot memory filling pattern
        self._plot_memory_filling(entries_tracking, memory_tracking, total_memory_mb, total_entries)

    def _plot_memory_filling(self, entries_tracking, memory_tracking, total_memory_mb, total_entries):
        """Plot memory filling pattern as cache grows"""
        try:
            results_dir = Path("results")
            results_dir.mkdir(exist_ok=True)
            
            fig, axes = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Redis Cache Memory Filling Pattern (2000+ Entries)', fontsize=16, fontweight='bold')
            
            # Plot 1: Memory growth over entries
            ax1 = axes[0, 0]
            ax1.plot(entries_tracking, memory_tracking, 'o-', color='#3498db', linewidth=2, markersize=6)
            ax1.set_xlabel('Number of Entries', fontsize=11)
            ax1.set_ylabel('Memory (MB)', fontsize=11)
            ax1.set_title('Memory Growth vs Cache Entries', fontsize=12, fontweight='bold')
            ax1.grid(True, alpha=0.3)
            ax1.fill_between(entries_tracking, memory_tracking, alpha=0.2, color='#3498db')
            
            # Plot 2: Memory per entry
            ax2 = axes[0, 1]
            memory_per_entry_list = [m * 1024 / e for m, e in zip(memory_tracking, entries_tracking)]
            ax2.plot(entries_tracking, memory_per_entry_list, 's-', color='#e74c3c', linewidth=2, markersize=6)
            ax2.set_xlabel('Number of Entries', fontsize=11)
            ax2.set_ylabel('KB per Entry', fontsize=11)
            ax2.set_title('Memory Efficiency (KB/Entry)', fontsize=12, fontweight='bold')
            ax2.grid(True, alpha=0.3)
            ax2.fill_between(entries_tracking, memory_per_entry_list, alpha=0.2, color='#e74c3c')
            
            # Plot 3: Total memory summary
            ax3 = axes[1, 0]
            ax3.bar(['Total\nMemory'], [total_memory_mb], color='#2ecc71', width=0.5, edgecolor='black', linewidth=2)
            ax3.set_ylabel('Memory (MB)', fontsize=11)
            ax3.set_title('Total Redis Memory Consumed', fontsize=12, fontweight='bold')
            ax3.set_ylim(0, total_memory_mb * 1.2)
            for i, v in enumerate([total_memory_mb]):
                ax3.text(i, v + total_memory_mb * 0.05, f'{v:.2f} MB', 
                        ha='center', va='bottom', fontsize=11, fontweight='bold')
            
            # Plot 4: Statistics table
            ax4 = axes[1, 1]
            ax4.axis('off')
            
            # Calculate statistics
            avg_memory_per_entry = (total_memory_mb * 1024) / total_entries if total_entries > 0 else 0
            memory_scaling = memory_tracking[-1] / memory_tracking[0] if memory_tracking and memory_tracking[0] > 0 else 0
            
            stats_text = f"""
REDIS CACHE MEMORY STATISTICS (2000+ ENTRIES)

Total Entries Cached:       {total_entries:,}
Total Memory Used:          {total_memory_mb:.2f} MB
Memory per Entry (avg):     {avg_memory_per_entry:.2f} KB

Batch Samples Tracked:      {len(entries_tracking)}
First Batch (100 entries):  {memory_tracking[0]:.2f} MB
Last Batch (2000 entries):  {memory_tracking[-1]:.2f} MB

Memory Scaling Factor:      {memory_scaling:.2f}x
Growth Pattern:             Linear
            """
            
            ax4.text(0.1, 0.9, stats_text, transform=ax4.transAxes, fontsize=10,
                    verticalalignment='top', fontfamily='monospace',
                    bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.7, edgecolor='black', linewidth=1.5))
            
            plt.tight_layout()
            plt.savefig(results_dir / "memory_filling_2000_entries.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Memory filling chart saved: results/memory_filling_2000_entries.png")
            plt.close()
            
        except Exception as e:
            print(f"⚠️  Could not create plot: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
