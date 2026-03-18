"""
Test: Cache Hit Rate
Validates that the cache achieves meaningful hit rates on synthetic workloads.
"""
import sys
import os
import csv
import time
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
    CACHE_TTL_SECONDS
)


class TestCacheHitRate:
    """Test suite for cache hit rate measurement"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Clear cache before and after each test"""
        invalidate_all_cache()
        yield
        invalidate_all_cache()

    def load_synthetic_workload(self, filepath):
        """Load synthetic workload from CSV"""
        queries = []
        with open(filepath, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                # Repeat query based on repetition_count to simulate realistic workload
                count = int(row['repetition_count'])
                for _ in range(count):
                    queries.append(row['query_text'])
        return queries

    def test_meaningful_hit_rate_on_workload(self):
        """
        Acceptance: Meaningful hit rate on synthetic workload
        Validates that repeated queries achieve >50% cache hit rate
        """
        # Load synthetic workload
        workload_path = Path(__file__).parent.parent / "data" / "synthetic_workload.csv"
        queries = self.load_synthetic_workload(str(workload_path))
        
        assert len(queries) > 0, "Workload should have queries"
        
        # Track hits and misses
        hits = 0
        misses = 0
        latencies = []
        
        # Execute workload and count hits/misses
        for query in queries:
            start = time.perf_counter()
            get_or_create_embedding(query)
            latency = (time.perf_counter() - start) * 1000
            latencies.append(latency)
            
            # Cache hit typically <5ms, miss typically >50ms
            if latency < 10:
                hits += 1
            else:
                misses += 1
        
        total = hits + misses
        hit_rate = (hits / total) * 100
        
        print(f"\n✅ Cache Statistics:")
        print(f"   Total queries: {total}")
        print(f"   Cache hits: {hits}")
        print(f"   Cache misses: {misses}")
        print(f"   Hit rate: {hit_rate:.2f}%")
        
        # Acceptance criterion: >50% hit rate
        assert hit_rate >= 50, f"Hit rate {hit_rate:.2f}% should be >= 50%"
        
        # Plot hit rate and latency
        self._plot_hit_rate_workload(hits, misses, latencies)

    def test_cache_hit_rate_increases_with_repetition(self):
        """
        Validates that cache hit rate increases as queries are repeated
        """
        queries = ["Machine learning basics"] * 50
        
        # First half: expect mostly misses
        hits_first = 0
        latencies_first = []
        for query in queries[:25]:
            start = time.perf_counter()
            get_or_create_embedding(query)
            latency = (time.perf_counter() - start) * 1000
            latencies_first.append(latency)
            if latency < 10:
                hits_first += 1
        
        hit_rate_first = (hits_first / 25) * 100
        
        # Second half: expect mostly hits
        hits_second = 0
        latencies_second = []
        for query in queries[25:]:
            start = time.perf_counter()
            get_or_create_embedding(query)
            latency = (time.perf_counter() - start) * 1000
            latencies_second.append(latency)
            if latency < 10:
                hits_second += 1
        
        hit_rate_second = (hits_second / 25) * 100
        
        print(f"\n✅ Hit Rate Progression:")
        print(f"   First 25 queries hit rate: {hit_rate_first:.2f}%")
        print(f"   Second 25 queries hit rate: {hit_rate_second:.2f}%")
        
        # Second batch should have equal or higher hit rate than first
        assert hit_rate_second >= hit_rate_first, \
            f"Hit rate should not decrease: {hit_rate_first:.2f}% -> {hit_rate_second:.2f}%"
        
        # Plot progression
        self._plot_hit_rate_progression(latencies_first, latencies_second, hit_rate_first, hit_rate_second)

    def test_different_queries_all_cached(self):
        """
        Validates that different queries can all be cached
        """
        test_queries = [
            "What is machine learning?",
            "Explain deep neural networks",
            "How does backpropagation work?",
            "What is Redis?",
            "Tell me about transformers"
        ]
        
        # First pass: cache all queries
        for query in test_queries:
            get_or_create_embedding(query)
        
        # Second pass: all should be hits
        hits = 0
        for query in test_queries:
            start = time.perf_counter()
            get_or_create_embedding(query)
            latency = (time.perf_counter() - start) * 1000
            if latency < 10:
                hits += 1
        
        hit_rate = (hits / len(test_queries)) * 100
        
        print(f"\n✅ Different Queries Hit Rate:")
        print(f"   Unique queries: {len(test_queries)}")
        print(f"   Cache hits on second pass: {hits}")
        print(f"   Hit rate: {hit_rate:.2f}%")
        
        assert hits == len(test_queries), "All queries should be cached"

    def test_cache_size_tracking(self):
        """
        Validates that cache size grows appropriately with cached entries
        """
        queries = ["Query " + str(i) for i in range(20)]
        
        # Cache all queries
        for query in queries:
            get_or_create_embedding(query)
        
        cache_info = get_cache_info()
        
        print(f"\n✅ Cache Size Info:")
        print(f"   Total keys: {cache_info['db_keys']}")
        print(f"   Used memory: {cache_info['used_memory_human']}")
        
        assert cache_info['db_keys'] > 0, "Cache should have entries"
        assert cache_info['used_memory'] > 0, "Cache should use memory"


    def _plot_hit_rate_workload(self, hits, misses, latencies):
        """Plot hit/miss distribution and latency histogram"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Hit Rate Analysis - Synthetic Workload', fontsize=16, fontweight='bold')
            
            # Plot 1: Hit/Miss Pie Chart
            colors = ['#2ecc71', '#e74c3c']
            ax1.pie([hits, misses], labels=['Hits', 'Misses'], autopct='%1.1f%%', 
                   colors=colors, startangle=90)
            ax1.set_title('Hit vs Miss Distribution')
            
            # Plot 2: Latency Histogram
            ax2.hist(latencies, bins=30, color='#3498db', edgecolor='black', alpha=0.7)
            ax2.axvline(10, color='red', linestyle='--', linewidth=2, label='Hit/Miss Threshold (10ms)')
            ax2.set_xlabel('Latency (ms)')
            ax2.set_ylabel('Frequency')
            ax2.set_title('Latency Distribution')
            ax2.legend()
            ax2.grid(alpha=0.3)
            
            # Plot 3: Cumulative Latency
            sorted_latencies = sorted(latencies)
            cumulative = list(range(1, len(sorted_latencies) + 1))
            ax3.plot(sorted_latencies, cumulative, color='#9b59b6', linewidth=2)
            ax3.fill_between(sorted_latencies, cumulative, alpha=0.3, color='#9b59b6')
            ax3.set_xlabel('Latency (ms)')
            ax3.set_ylabel('Request Count')
            ax3.set_title('Cumulative Latency CDF')
            ax3.grid(alpha=0.3)
            
            # Plot 4: Statistics Table
            stats_text = f"""
Workload Statistics:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Total Requests: {len(latencies)}
Cache Hits: {hits}
Cache Misses: {misses}
Hit Rate: {(hits/(hits+misses)*100):.2f}%

Latency (ms):
  Mean: {sum(latencies)/len(latencies):.2f}
  Min: {min(latencies):.2f}
  Max: {max(latencies):.2f}
  P95: {sorted(latencies)[int(len(latencies)*0.95)]:.2f}
  P99: {sorted(latencies)[int(len(latencies)*0.99)]:.2f}
            """
            ax4.text(0.1, 0.5, stats_text, fontfamily='monospace', fontsize=10, 
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            plt.savefig(Path(__file__).parent.parent / "results" / "hit_rate_workload.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/hit_rate_workload.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")

    def _plot_hit_rate_progression(self, latencies_first, latencies_second, hit_rate_first, hit_rate_second):
        """Plot cache hit rate progression as queries are repeated"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Hit Rate Progression - Repetition Warmup', fontsize=16, fontweight='bold')
            
            # Plot 1: Hit Rate Comparison
            phases = ['First 25 Queries', 'Second 25 Queries']
            hit_rates = [hit_rate_first, hit_rate_second]
            colors_bar = ['#e74c3c', '#2ecc71']
            bars = ax1.bar(phases, hit_rates, color=colors_bar, edgecolor='black', linewidth=2)
            ax1.set_ylabel('Hit Rate (%)')
            ax1.set_title('Hit Rate Progression')
            ax1.set_ylim(0, 105)
            for bar, rate in zip(bars, hit_rates):
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{rate:.1f}%', ha='center', va='bottom', fontweight='bold')
            ax1.grid(axis='y', alpha=0.3)
            
            # Plot 2: Latency by Phase
            ax2.boxplot([latencies_first, latencies_second], labels=phases, patch_artist=True)
            ax2.set_ylabel('Latency (ms)')
            ax2.set_title('Latency Distribution by Phase')
            ax2.grid(axis='y', alpha=0.3)
            
            # Plot 3: Cumulative Latency by Phase
            sorted_first = sorted(latencies_first)
            sorted_second = sorted(latencies_second)
            ax3.plot(sorted_first, range(1, len(sorted_first)+1), 'o-', label='First Phase', linewidth=2, markersize=4)
            ax3.plot(sorted_second, range(1, len(sorted_second)+1), 's-', label='Second Phase', linewidth=2, markersize=4)
            ax3.set_xlabel('Latency (ms)')
            ax3.set_ylabel('Request Count')
            ax3.set_title('Cumulative Latency CDF by Phase')
            ax3.legend()
            ax3.grid(alpha=0.3)
            
            # Plot 4: Improvement Metrics
            avg_first = sum(latencies_first) / len(latencies_first)
            avg_second = sum(latencies_second) / len(latencies_second)
            speedup = avg_first / avg_second if avg_second > 0 else 0
            improvement_text = f"""
Cache Warmup Progress:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Phase 1 Hit Rate: {hit_rate_first:.2f}%
Phase 2 Hit Rate: {hit_rate_second:.2f}%
Hit Rate Improvement: {hit_rate_second - hit_rate_first:.2f}%

Phase 1 Avg Latency: {avg_first:.2f} ms
Phase 2 Avg Latency: {avg_second:.2f} ms
Speedup: {speedup:.2f}x faster

Min Latency:
  Phase 1: {min(latencies_first):.2f} ms
  Phase 2: {min(latencies_second):.2f} ms
            """
            ax4.text(0.1, 0.5, improvement_text, fontfamily='monospace', fontsize=10,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightblue', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            plt.savefig(Path(__file__).parent.parent / "results" / "hit_rate_progression.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/hit_rate_progression.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
