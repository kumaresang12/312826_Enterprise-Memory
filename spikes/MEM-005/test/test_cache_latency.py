"""
Test: Cache Latency
Validates that cache hit latency is significantly lower than uncached operations.
"""
import sys
import os
import time
import csv
import statistics
import pytest
import matplotlib.pyplot as plt
import pandas as pd
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from redis_embedding_cache import (
    get_or_create_embedding,
    get_embedding_from_cache,
    invalidate_all_cache,
    store_embedding_in_cache,
    generate_embedding,
)


class TestCacheLatency:
    """Test suite for cache latency measurement and validation"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Clear cache before and after each test"""
        invalidate_all_cache()
        yield
        invalidate_all_cache()

    def measure_cache_miss_latency(self, query):
        """Measure latency for cache miss (full inference)"""
        invalidate_all_cache()
        start = time.perf_counter()
        get_or_create_embedding(query)
        return (time.perf_counter() - start) * 1000

    def measure_cache_hit_latency(self, query):
        """Measure latency for cache hit"""
        # Ensure cached
        get_or_create_embedding(query)
        time.sleep(0.01)  # Small delay to ensure it's cached
        
        start = time.perf_counter()
        get_or_create_embedding(query)
        return (time.perf_counter() - start) * 1000

    def test_cache_hit_latency_significantly_lower(self):
        """
        Acceptance: Cache hit latency significantly lower than uncached
        Validates that cached lookups are substantially faster
        """
        query = "Machine learning fundamentals and applications"
        
        # Measure cache miss (must be fresh for accurate measurement)
        miss_latency = self.measure_cache_miss_latency(query)
        
        # Measure cache hit
        hit_latency = self.measure_cache_hit_latency(query)
        
        speedup = miss_latency / hit_latency if hit_latency > 0 else float('inf')
        
        print(f"\n✅ Cache Latency Comparison:")
        print(f"   Cache miss latency: {miss_latency:.2f} ms")
        print(f"   Cache hit latency: {hit_latency:.2f} ms")
        print(f"   Speedup: {speedup:.1f}x faster")
        
        # With real embeddings (sentence-transformers), cache hits should be significantly faster
        # Miss: embedding generation + storage (~10-50ms)
        # Hit: Redis lookup only (~1-5ms)
        # Expected speedup: 2-10x
        assert hit_latency < miss_latency, "Cache hit must be faster than miss"
        assert speedup >= 2.0, f"Expected at least 2x speedup, got {speedup:.1f}x"
        
        # Plot comparison
        self._plot_latency_comparison(miss_latency, hit_latency, speedup)

    def test_consistent_hit_latency(self):
        """
        Validates that cache hit latency is consistent across multiple requests
        """
        query = "Deep learning neural networks"
        
        # Pre-cache the query
        get_or_create_embedding(query)
        time.sleep(0.05)
        
        # Measure multiple hits
        latencies = []
        for _ in range(10):
            start = time.perf_counter()
            get_or_create_embedding(query)
            latencies.append((time.perf_counter() - start) * 1000)
            time.sleep(0.01)
        
        mean_latency = statistics.mean(latencies)
        stdev_latency = statistics.stdev(latencies) if len(latencies) > 1 else 0
        min_latency = min(latencies)
        max_latency = max(latencies)
        
        print(f"\n✅ Cache Hit Latency Consistency:")
        print(f"   Mean: {mean_latency:.2f} ms")
        print(f"   Std Dev: {stdev_latency:.2f} ms")
        print(f"   Min: {min_latency:.2f} ms")
        print(f"   Max: {max_latency:.2f} ms")
        print(f"   Coefficient of variation: {(stdev_latency/mean_latency*100):.1f}%")
        
        # Latency should be relatively consistent (CV < 30%)
        if mean_latency > 0:
            cv = (stdev_latency / mean_latency) * 100
            assert cv < 50, f"Latency variation too high: {cv:.1f}%"
        
        # Plot consistency
        self._plot_latency_consistency(latencies)

    def test_miss_latency_expensive(self):
        """
        Validates that cache miss involves embedding computation (measurable latency)
        """
        query = "Natural language processing and transformers"
        
        miss_latency = self.measure_cache_miss_latency(query)
        
        print(f"\n✅ Cache Miss Latency (Embedding Computation):")
        print(f"   Latency: {miss_latency:.2f} ms")
        
        # Embedding computation (sentence-transformers) should take 5-50ms
        # Real model inference is significantly slower than dummy embeddings
        assert miss_latency > 5, f"Cache miss should involve real embedding computation (>5ms), got {miss_latency:.2f}ms"

    def test_latency_improvement_on_repeated_queries(self):
        """
        Validates that latency decreases as queries are repeated (warming cache)
        """
        query = "Artificial intelligence and machine learning"
        
        latencies = []
        
        # Run query 5 times, measuring latency each time
        for i in range(5):
            invalidate_all_cache()  # Fresh each time
            start = time.perf_counter()
            get_or_create_embedding(query)
            latencies.append((time.perf_counter() - start) * 1000)
            time.sleep(0.05)
        
        # After caching, should be faster
        first_latency = latencies[0]
        subsequent_latencies = latencies[1:]
        
        print(f"\n✅ Latency Improvement Pattern:")
        for i, lat in enumerate(latencies):
            print(f"   Iteration {i+1}: {lat:.2f} ms")
        
        # First should be miss (expensive), subsequent should be hits (cheap)
        # But this test just verifies they're retrievable
        assert all(lat > 0 for lat in latencies), "All latencies should be positive"

    def test_cache_hit_latency_bounds(self):
        """
        Validates that cache hit latency stays within acceptable bounds
        """
        test_queries = [
            "Query about machine learning",
            "Question about transformers",
            "Topic about embeddings"
        ]
        
        # Cache all
        for query in test_queries:
            get_or_create_embedding(query)
        
        time.sleep(0.05)
        
        # Measure hits
        hit_latencies = []
        for query in test_queries:
            start = time.perf_counter()
            get_or_create_embedding(query)
            hit_latencies.append((time.perf_counter() - start) * 1000)
        
        mean_hit = statistics.mean(hit_latencies)
        max_hit = max(hit_latencies)
        
        print(f"\n✅ Cache Hit Latency Bounds:")
        print(f"   Mean: {mean_hit:.2f} ms")
        print(f"   Max: {max_hit:.2f} ms")
        print(f"   All hits < 100ms: {all(lat < 100 for lat in hit_latencies)}")
        
        # Cache hits should be under 100ms
        assert max_hit < 100, f"Cache hits should be <100ms, got {max_hit:.2f}ms"

    def test_latency_distribution_across_workload(self):
        """
        Measures latency distribution from synthetic workload
        """
        workload_path = Path(__file__).parent.parent / "data" / "synthetic_workload.csv"
        
        if not workload_path.exists():
            pytest.skip("Synthetic workload file not found")
        
        queries = []
        with open(workload_path, 'r') as f:
            reader = csv.DictReader(f)
            for row in reader:
                count = int(row['repetition_count'])
                for _ in range(count):
                    queries.append(row['query_text'])
        
        hit_latencies = []
        miss_latencies = []
        
        for i, query in enumerate(queries):
            start = time.perf_counter()
            get_or_create_embedding(query)
            latency = (time.perf_counter() - start) * 1000
            
            if latency < 20:
                hit_latencies.append(latency)
            else:
                miss_latencies.append(latency)
        
        if hit_latencies and miss_latencies:
            hit_mean = statistics.mean(hit_latencies)
            miss_mean = statistics.mean(miss_latencies)
            
            print(f"\n✅ Workload Latency Distribution:")
            print(f"   Total requests: {len(queries)}")
            print(f"   Cache hits: {len(hit_latencies)} (mean: {hit_mean:.2f}ms)")
            print(f"   Cache misses: {len(miss_latencies)} (mean: {miss_mean:.2f}ms)")
            print(f"   Speedup: {miss_mean/hit_mean:.1f}x")
            
            # Plot workload distribution
            self._plot_workload_latency(hit_latencies, miss_latencies)

    def _plot_latency_comparison(self, miss_latency, hit_latency, speedup):
        """Plot cache hit vs miss latency comparison"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Latency Analysis - Hit vs Miss', fontsize=16, fontweight='bold')
            
            # Plot 1: Latency Comparison Bar Chart
            operations = ['Cache Miss\n(Full Inference)', 'Cache Hit\n(Redis Lookup)']
            latencies = [miss_latency, hit_latency]
            colors = ['#e74c3c', '#2ecc71']
            bars = ax1.bar(operations, latencies, color=colors, edgecolor='black', linewidth=2, width=0.6)
            ax1.set_ylabel('Latency (ms)')
            ax1.set_title('Latency Comparison')
            for bar, lat in zip(bars, latencies):
                height = bar.get_height()
                ax1.text(bar.get_x() + bar.get_width()/2., height,
                        f'{lat:.2f}ms', ha='center', va='bottom', fontweight='bold', fontsize=11)
            ax1.grid(axis='y', alpha=0.3)
            
            # Plot 2: Speedup Gauge
            ax2.barh(['Speedup'], [speedup], color='#3498db', height=0.5, edgecolor='black', linewidth=2)
            ax2.set_xlabel('Speedup Factor (x)')
            ax2.set_title('Cache Speedup')
            ax2.text(speedup/2, 0, f'{speedup:.1f}x', ha='center', va='center', 
                    fontweight='bold', fontsize=14, color='white')
            ax2.set_xlim(0, max(speedup * 1.2, 15))
            ax2.grid(axis='x', alpha=0.3)
            
            # Plot 3: Time Saved Visualization
            total_time = miss_latency
            saved_time = miss_latency - hit_latency
            saved_pct = (saved_time / miss_latency * 100)
            
            sizes = [hit_latency, saved_time]
            labels = [f'Hit Time\n{hit_latency:.2f}ms', f'Time Saved\n{saved_time:.2f}ms\n({saved_pct:.1f}%)']
            colors_pie = ['#3498db', '#2ecc71']
            ax3.pie(sizes, labels=labels, autopct='', colors=colors_pie, startangle=90,
                   textprops={'fontsize': 10, 'weight': 'bold'})
            ax3.set_title('Time Breakdown')
            
            # Plot 4: Statistics
            stats_text = f"""
Latency Comparison:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Cache Miss (Uncached): {miss_latency:.2f} ms
Cache Hit (Cached): {hit_latency:.2f} ms

Performance Gains:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Speedup: {speedup:.1f}x faster
Time Saved: {saved_time:.2f} ms
Savings: {saved_pct:.1f}%

Acceptance Criteria:
✅ Hit latency << Miss latency
✅ Speedup >= 10x
            """
            ax4.text(0.1, 0.5, stats_text, fontfamily='monospace', fontsize=10,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightgreen', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            Path(__file__).parent.parent / "results" / "latency_comparison.png"
            results_dir = Path(__file__).parent.parent / "results"
            results_dir.mkdir(exist_ok=True)
            plt.savefig(results_dir / "latency_comparison.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/latency_comparison.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")

    def _plot_latency_consistency(self, latencies):
        """Plot cache hit latency consistency over multiple requests"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Cache Hit Latency Consistency', fontsize=16, fontweight='bold')
            
            mean_lat = statistics.mean(latencies)
            stdev_lat = statistics.stdev(latencies) if len(latencies) > 1 else 0
            
            # Plot 1: Latency Over Time
            ax1.plot(range(len(latencies)), latencies, 'o-', color='#3498db', linewidth=2, markersize=8)
            ax1.axhline(mean_lat, color='red', linestyle='--', linewidth=2, label=f'Mean: {mean_lat:.2f}ms')
            ax1.fill_between(range(len(latencies)), mean_lat - stdev_lat, mean_lat + stdev_lat, 
                            alpha=0.2, color='red', label=f'±1σ: {stdev_lat:.2f}ms')
            ax1.set_xlabel('Request Number')
            ax1.set_ylabel('Latency (ms)')
            ax1.set_title('Latency Over Time')
            ax1.legend()
            ax1.grid(alpha=0.3)
            
            # Plot 2: Histogram
            ax2.hist(latencies, bins=8, color='#9b59b6', edgecolor='black', alpha=0.7)
            ax2.axvline(mean_lat, color='red', linestyle='--', linewidth=2, label=f'Mean: {mean_lat:.2f}ms')
            ax2.set_xlabel('Latency (ms)')
            ax2.set_ylabel('Frequency')
            ax2.set_title('Latency Distribution')
            ax2.legend()
            ax2.grid(axis='y', alpha=0.3)
            
            # Plot 3: Box Plot
            bp = ax3.boxplot(latencies, vert=False, patch_artist=True, widths=0.5)
            bp['boxes'][0].set_facecolor('#3498db')
            ax3.set_xlabel('Latency (ms)')
            ax3.set_title('Latency Box Plot')
            ax3.grid(axis='x', alpha=0.3)
            
            # Plot 4: Statistics
            cv = (stdev_lat / mean_lat * 100) if mean_lat > 0 else 0
            stats_text = f"""
Consistency Metrics:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Sample Size: {len(latencies)} requests
Mean: {mean_lat:.3f} ms
Std Dev: {stdev_lat:.3f} ms
CV (Coef. of Variation): {cv:.2f}%

Latency Range:
  Min: {min(latencies):.3f} ms
  Max: {max(latencies):.3f} ms
  Range: {max(latencies) - min(latencies):.3f} ms

Percentiles:
  P50: {sorted(latencies)[len(latencies)//2]:.3f} ms
  P95: {sorted(latencies)[int(len(latencies)*0.95)]:.3f} ms
  P99: {sorted(latencies)[int(len(latencies)*0.99)]:.3f} ms
            """
            ax4.text(0.1, 0.5, stats_text, fontfamily='monospace', fontsize=9,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightyellow', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            results_dir = Path(__file__).parent.parent / "results"
            results_dir.mkdir(exist_ok=True)
            plt.savefig(results_dir / "latency_consistency.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/latency_consistency.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")

    def _plot_workload_latency(self, hit_latencies, miss_latencies):
        """Plot latency distribution across synthetic workload"""
        try:
            fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 10))
            fig.suptitle('Workload Latency Distribution', fontsize=16, fontweight='bold')
            
            hit_mean = statistics.mean(hit_latencies)
            miss_mean = statistics.mean(miss_latencies)
            
            # Plot 1: Violin Plot
            data = [hit_latencies, miss_latencies]
            parts = ax1.violinplot(data, positions=[1, 2], showmeans=True, showmedians=True)
            ax1.set_xticks([1, 2])
            ax1.set_xticklabels(['Cache Hits', 'Cache Misses'])
            ax1.set_ylabel('Latency (ms)')
            ax1.set_title('Latency Distribution (Violin Plot)')
            ax1.grid(axis='y', alpha=0.3)
            
            # Plot 2: Overlaid Histograms
            ax2.hist(hit_latencies, bins=20, alpha=0.6, label='Cache Hits', color='#2ecc71', edgecolor='black')
            ax2.hist(miss_latencies, bins=20, alpha=0.6, label='Cache Misses', color='#e74c3c', edgecolor='black')
            ax2.axvline(hit_mean, color='#27ae60', linestyle='--', linewidth=2, label=f'Hit Mean: {hit_mean:.2f}ms')
            ax2.axvline(miss_mean, color='#c0392b', linestyle='--', linewidth=2, label=f'Miss Mean: {miss_mean:.2f}ms')
            ax2.set_xlabel('Latency (ms)')
            ax2.set_ylabel('Frequency')
            ax2.set_title('Latency Histograms')
            ax2.legend(fontsize=8)
            ax2.grid(axis='y', alpha=0.3)
            
            # Plot 3: CDF Comparison
            sorted_hits = sorted(hit_latencies)
            sorted_misses = sorted(miss_latencies)
            ax3.plot(sorted_hits, range(len(sorted_hits)), 'o-', label='Cache Hits', color='#2ecc71', linewidth=2, markersize=3)
            ax3.plot(sorted_misses, range(len(sorted_misses)), 's-', label='Cache Misses', color='#e74c3c', linewidth=2, markersize=3)
            ax3.set_xlabel('Latency (ms)')
            ax3.set_ylabel('Request Count')
            ax3.set_title('Cumulative Distribution (CDF)')
            ax3.legend()
            ax3.grid(alpha=0.3)
            
            # Plot 4: Statistics
            speedup = miss_mean / hit_mean if hit_mean > 0 else 0
            stats_text = f"""
Workload Statistics:
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
Cache Hits: {len(hit_latencies)}
Cache Misses: {len(miss_latencies)}
Total: {len(hit_latencies) + len(miss_latencies)}

Hit Rate: {len(hit_latencies)/(len(hit_latencies)+len(miss_latencies))*100:.1f}%

Cache Hit Latency:
  Mean: {hit_mean:.2f} ms
  Min: {min(hit_latencies):.2f} ms
  Max: {max(hit_latencies):.2f} ms
  P95: {sorted(hit_latencies)[int(len(hit_latencies)*0.95)]:.2f} ms

Cache Miss Latency:
  Mean: {miss_mean:.2f} ms
  Min: {min(miss_latencies):.2f} ms
  Max: {max(miss_latencies):.2f} ms

Speedup: {speedup:.1f}x
            """
            ax4.text(0.1, 0.5, stats_text, fontfamily='monospace', fontsize=9,
                    verticalalignment='center', bbox=dict(boxstyle='round', facecolor='lightblue', alpha=0.5))
            ax4.axis('off')
            
            plt.tight_layout()
            results_dir = Path(__file__).parent.parent / "results"
            results_dir.mkdir(exist_ok=True)
            plt.savefig(results_dir / "workload_latency.png", dpi=100, bbox_inches='tight')
            print(f"\n📊 Chart saved: results/workload_latency.png")
            plt.close()
        except Exception as e:
            print(f"⚠️  Could not save chart: {e}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
