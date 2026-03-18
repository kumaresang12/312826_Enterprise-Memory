"""
Grid Analyzer - Analyze multiple evaluation metrics JSON files and produce comparison summary.

This script reads all metrics JSON files from the metrics/ folder and creates:
1. A comparison table across all strategies and chunk sizes
2. Recommendations for best strategy based on different criteria
3. Export to CSV for further analysis

Usage:
    python grid_analyzer.py
    python grid_analyzer.py --metrics-dir custom_metrics/
    python grid_analyzer.py --export-csv results.csv
"""

import os
import json
import argparse
from pathlib import Path
from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from datetime import datetime


@dataclass
class EvaluationResult:
    """Single evaluation result from JSON file."""
    filename: str
    session_id: str
    strategy: str
    model: str
    chunk_size: int
    chunk_overlap: int
    timestamp: str
    
    # Latency
    total_ingestion_ms: float
    chunking_ms: float
    embedding_ms: float
    storage_ms: float
    avg_search_ms: float
    
    # Tokens & Cost
    total_tokens: int
    total_cost_usd: float
    
    # Chunks
    total_chunks: int
    avg_tokens_per_chunk: int
    
    # Quality (if available)
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    mrr: float = 0.0
    ndcg: float = 0.0


def load_metrics_file(filepath: str) -> Optional[EvaluationResult]:
    """Load a single metrics JSON file."""
    try:
        with open(filepath, 'r') as f:
            data = json.load(f)
        
        # Extract configuration
        config = data.get('configuration', {})
        chunk_size = config.get('chunk_size', 0)
        chunk_overlap = config.get('chunk_overlap', 0)
        
        # Handle old format without configuration section
        if chunk_size == 0:
            # Try to extract from filename or default
            chunk_size = 200  # default
        
        # Extract latency
        latency = data.get('latency', {})
        
        # Extract tokens
        tokens = data.get('tokens', {})
        
        # Extract cost
        cost = data.get('cost', {})
        
        # Extract chunks
        chunks = data.get('chunks', {})
        total_chunks = chunks.get('total_chunks', chunks.get('total', 0))
        
        # Extract quality
        quality = data.get('quality', {})
        
        return EvaluationResult(
            filename=os.path.basename(filepath),
            session_id=data.get('session_id', ''),
            strategy=data.get('strategy', 'unknown'),
            model=data.get('model', 'unknown'),
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            timestamp=data.get('timestamp', ''),
            
            total_ingestion_ms=latency.get('total_ingestion_ms', 0),
            chunking_ms=latency.get('chunking_ms', 0),
            embedding_ms=latency.get('embedding_ms', 0),
            storage_ms=latency.get('storage_ms', 0),
            avg_search_ms=latency.get('avg_search_ms', 0),
            
            total_tokens=tokens.get('total', 0),
            total_cost_usd=cost.get('total_usd', 0),
            
            total_chunks=total_chunks,
            avg_tokens_per_chunk=chunks.get('avg_tokens_per_chunk', 0),
            
            precision=quality.get('precision', 0),
            recall=quality.get('recall', 0),
            f1_score=quality.get('f1_score', 0),
            mrr=quality.get('mrr', 0),
            ndcg=quality.get('ndcg', 0),
        )
    except Exception as e:
        print(f"Warning: Could not load {filepath}: {e}")
        return None


def load_all_metrics(metrics_dir: str) -> List[EvaluationResult]:
    """Load all metrics JSON files from directory."""
    results = []
    metrics_path = Path(metrics_dir)
    
    # Check if directory exists, if not try current directory
    if not metrics_path.exists():
        print(f"Directory not found: {metrics_dir}, checking current directory...")
        metrics_path = Path(".")
    
    # Look for metrics_*.json files
    json_files = list(metrics_path.glob("metrics_*.json"))
    
    if not json_files:
        # Also try the metrics/ subdirectory
        metrics_subdir = Path("metrics")
        if metrics_subdir.exists():
            json_files = list(metrics_subdir.glob("metrics_*.json"))
    
    print(f"Found {len(json_files)} metrics files")
    
    for filepath in sorted(json_files):
        result = load_metrics_file(str(filepath))
        if result:
            results.append(result)
    
    print(f"Successfully loaded {len(results)} evaluation results")
    return results


def print_comparison_table(results: List[EvaluationResult]):
    """Print a formatted comparison table."""
    if not results:
        print("No results to compare.")
        return
    
    print("\n" + "=" * 120)
    print("📊 GRID COMPARISON TABLE")
    print("=" * 120)
    
    # Header
    print(f"{'Strategy':<15} {'Chunk':<6} {'Overlap':<7} {'Chunks':<7} {'Avg Tok':<8} "
          f"{'Ingest(ms)':<11} {'Search(ms)':<11} {'Tokens':<8} {'Cost($)':<10} {'MRR':<6}")
    print("-" * 120)
    
    # Sort by strategy, then chunk_size
    sorted_results = sorted(results, key=lambda x: (x.strategy, x.chunk_size))
    
    for r in sorted_results:
        print(f"{r.strategy:<15} {r.chunk_size:<6} {r.chunk_overlap:<7} {r.total_chunks:<7} "
              f"{r.avg_tokens_per_chunk:<8} {r.total_ingestion_ms:<11.1f} {r.avg_search_ms:<11.2f} "
              f"{r.total_tokens:<8} ${r.total_cost_usd:<9.6f} {r.mrr:<6.4f}")
    
    print("-" * 120)


def print_strategy_summary(results: List[EvaluationResult]):
    """Print summary grouped by strategy."""
    if not results:
        return
    
    print("\n" + "=" * 80)
    print("📈 STRATEGY SUMMARY (averaged across chunk sizes)")
    print("=" * 80)
    
    # Group by strategy
    strategies: Dict[str, List[EvaluationResult]] = {}
    for r in results:
        if r.strategy not in strategies:
            strategies[r.strategy] = []
        strategies[r.strategy].append(r)
    
    print(f"{'Strategy':<15} {'Runs':<5} {'Avg Chunks':<11} {'Avg Ingest(ms)':<15} "
          f"{'Avg Search(ms)':<15} {'Avg Cost($)':<12}")
    print("-" * 80)
    
    strategy_stats = []
    for strategy, runs in sorted(strategies.items()):
        avg_chunks = sum(r.total_chunks for r in runs) / len(runs)
        avg_ingest = sum(r.total_ingestion_ms for r in runs) / len(runs)
        avg_search = sum(r.avg_search_ms for r in runs) / len(runs)
        avg_cost = sum(r.total_cost_usd for r in runs) / len(runs)
        
        strategy_stats.append({
            'strategy': strategy,
            'runs': len(runs),
            'avg_chunks': avg_chunks,
            'avg_ingest': avg_ingest,
            'avg_search': avg_search,
            'avg_cost': avg_cost,
        })
        
        print(f"{strategy:<15} {len(runs):<5} {avg_chunks:<11.1f} {avg_ingest:<15.1f} "
              f"{avg_search:<15.2f} ${avg_cost:<11.6f}")
    
    print("-" * 80)
    return strategy_stats


def print_chunk_size_summary(results: List[EvaluationResult]):
    """Print summary grouped by chunk size."""
    if not results:
        return
    
    print("\n" + "=" * 80)
    print("📏 CHUNK SIZE SUMMARY (averaged across strategies)")
    print("=" * 80)
    
    # Group by chunk size
    chunk_sizes: Dict[int, List[EvaluationResult]] = {}
    for r in results:
        if r.chunk_size not in chunk_sizes:
            chunk_sizes[r.chunk_size] = []
        chunk_sizes[r.chunk_size].append(r)
    
    print(f"{'Chunk Size':<12} {'Runs':<5} {'Avg Chunks':<11} {'Avg Ingest(ms)':<15} "
          f"{'Avg Search(ms)':<15} {'Avg Cost($)':<12}")
    print("-" * 80)
    
    for size, runs in sorted(chunk_sizes.items()):
        avg_chunks = sum(r.total_chunks for r in runs) / len(runs)
        avg_ingest = sum(r.total_ingestion_ms for r in runs) / len(runs)
        avg_search = sum(r.avg_search_ms for r in runs) / len(runs)
        avg_cost = sum(r.total_cost_usd for r in runs) / len(runs)
        
        print(f"{size:<12} {len(runs):<5} {avg_chunks:<11.1f} {avg_ingest:<15.1f} "
              f"{avg_search:<15.2f} ${avg_cost:<11.6f}")
    
    print("-" * 80)


def print_recommendations(results: List[EvaluationResult]):
    """Print recommendations based on different criteria."""
    if not results:
        return
    
    print("\n" + "=" * 80)
    print("🏆 RECOMMENDATIONS")
    print("=" * 80)
    
    # Best by different criteria
    criteria = [
        ("⚡ Fastest Ingestion", lambda r: r.total_ingestion_ms, False),
        ("🔍 Fastest Search", lambda r: r.avg_search_ms, False),
        ("💰 Lowest Cost", lambda r: r.total_cost_usd, False),
        ("📊 Most Chunks (granular)", lambda r: r.total_chunks, True),
        ("📦 Fewest Chunks (compact)", lambda r: r.total_chunks, False),
        ("🎯 Best MRR (if available)", lambda r: r.mrr, True),
    ]
    
    for name, key_func, reverse in criteria:
        sorted_results = sorted(results, key=key_func, reverse=reverse)
        best = sorted_results[0]
        value = key_func(best)
        
        # Skip MRR if all zeros
        if "MRR" in name and value == 0:
            continue
        
        if "Cost" in name:
            value_str = f"${value:.6f}"
        elif "ms" in name.lower() or "Ingestion" in name or "Search" in name:
            value_str = f"{value:.2f}ms"
        else:
            value_str = f"{value}"
        
        print(f"\n{name}:")
        print(f"  Strategy: {best.strategy}")
        print(f"  Chunk Size: {best.chunk_size}")
        print(f"  Value: {value_str}")
    
    print("\n" + "-" * 80)
    
    # Overall recommendation
    print("\n📋 OVERALL RECOMMENDATION:")
    print("-" * 40)
    
    # Score each result (lower is better for most metrics)
    scored_results = []
    for r in results:
        # Normalize scores (0-1 scale, lower is better)
        max_ingest = max(x.total_ingestion_ms for x in results) or 1
        max_search = max(x.avg_search_ms for x in results) or 1
        max_cost = max(x.total_cost_usd for x in results) or 1
        
        score = (
            0.3 * (r.total_ingestion_ms / max_ingest) +  # 30% weight on ingestion speed
            0.4 * (r.avg_search_ms / max_search) +       # 40% weight on search speed
            0.3 * (r.total_cost_usd / max_cost)          # 30% weight on cost
        )
        scored_results.append((r, score))
    
    scored_results.sort(key=lambda x: x[1])
    best_overall = scored_results[0][0]
    
    print(f"  🥇 Best Overall: {best_overall.strategy} (chunk_size={best_overall.chunk_size})")
    print(f"     - Ingestion: {best_overall.total_ingestion_ms:.1f}ms")
    print(f"     - Search: {best_overall.avg_search_ms:.2f}ms")
    print(f"     - Cost: ${best_overall.total_cost_usd:.6f}")
    print(f"     - Chunks: {best_overall.total_chunks}")
    
    if len(scored_results) > 1:
        second = scored_results[1][0]
        print(f"\n  🥈 Runner-up: {second.strategy} (chunk_size={second.chunk_size})")
    
    if len(scored_results) > 2:
        third = scored_results[2][0]
        print(f"  🥉 Third: {third.strategy} (chunk_size={third.chunk_size})")


def export_to_csv(results: List[EvaluationResult], output_path: str):
    """Export results to CSV file."""
    import csv
    
    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)
        
        # Header
        writer.writerow([
            'strategy', 'chunk_size', 'chunk_overlap', 'total_chunks', 'avg_tokens_per_chunk',
            'total_ingestion_ms', 'chunking_ms', 'embedding_ms', 'storage_ms', 'avg_search_ms',
            'total_tokens', 'total_cost_usd',
            'precision', 'recall', 'f1_score', 'mrr', 'ndcg',
            'timestamp', 'session_id', 'filename'
        ])
        
        # Data rows
        for r in sorted(results, key=lambda x: (x.strategy, x.chunk_size)):
            writer.writerow([
                r.strategy, r.chunk_size, r.chunk_overlap, r.total_chunks, r.avg_tokens_per_chunk,
                round(r.total_ingestion_ms, 2), round(r.chunking_ms, 2), round(r.embedding_ms, 2), 
                round(r.storage_ms, 2), round(r.avg_search_ms, 2),
                r.total_tokens, f"{r.total_cost_usd:.5f}",
                round(r.precision, 4), round(r.recall, 4), round(r.f1_score, 4), 
                round(r.mrr, 4), round(r.ndcg, 4),
                r.timestamp, r.session_id, r.filename
            ])
    
    print(f"\n✅ Exported to CSV: {output_path}")


def generate_run_commands(strategies: List[str], chunk_sizes: List[int], 
                          document: str, queries: str) -> str:
    """Generate all commands needed for grid search."""
    commands = []
    
    for strategy in strategies:
        for chunk_size in chunk_sizes:
            cmd = f'python run_evaluation.py --file "{document}" --strategy {strategy} --chunk-size {chunk_size} --queries "{queries}"'
            commands.append(cmd)
    
    return commands


def print_run_guide(document: str = "test_data/Test_Corpus.docx"):
    """Print a guide for running all combinations."""
    strategies = [
        "fixed", "recursive", "semantic", "paragraph", 
        "sliding_window", "code_aware", "markdown_header", "parent_child"
    ]
    chunk_sizes = [100, 200, 300, 500]
    
    print("\n" + "=" * 80)
    print("📝 MANUAL GRID SEARCH GUIDE")
    print("=" * 80)
    print("\nFor each combination, run these steps:\n")
    print("1. Stop Milvus (Ctrl+C in Milvus terminal)")
    print("2. Run: .\\stop_milvus.ps1")
    print("3. Start Milvus: venv\\Scripts\\milvus-server.exe --proxy-port 19530")
    print("4. In another terminal, run the evaluation command")
    print("\n" + "-" * 80)
    print(f"Total combinations: {len(strategies)} strategies × {len(chunk_sizes)} chunk sizes = {len(strategies) * len(chunk_sizes)} runs")
    print("-" * 80)
    
    print("\n📋 ALL COMMANDS TO RUN:")
    print("-" * 80)
    
    run_num = 1
    for strategy in strategies:
        for chunk_size in chunk_sizes:
            print(f"\n# Run {run_num}: {strategy} @ {chunk_size}")
            print(f'python run_evaluation.py --file "{document}" --strategy {strategy} --chunk-size {chunk_size} --queries "your query here"')
            run_num += 1
    
    print("\n" + "=" * 80)
    print("After all runs, execute: python grid_analyzer.py")
    print("=" * 80)


def main():
    parser = argparse.ArgumentParser(
        description="Analyze evaluation metrics and produce grid comparison"
    )
    parser.add_argument(
        "--metrics-dir", "-d",
        default="metrics",
        help="Directory containing metrics JSON files (default: metrics/)"
    )
    parser.add_argument(
        "--export-csv", "-e",
        help="Export results to CSV file"
    )
    parser.add_argument(
        "--show-guide", "-g",
        action="store_true",
        help="Show manual grid search guide with all commands"
    )
    parser.add_argument(
        "--document",
        default="test_data/Test_Corpus.docx",
        help="Document path for generating run commands"
    )
    
    args = parser.parse_args()
    
    if args.show_guide:
        print_run_guide(args.document)
        return
    
    print("\n" + "=" * 80)
    print("🔍 GRID ANALYZER - Chunking Strategy Comparison")
    print("=" * 80)
    print(f"Metrics Directory: {args.metrics_dir}")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # Load all metrics
    results = load_all_metrics(args.metrics_dir)
    
    if not results:
        print("\n⚠️  No metrics files found!")
        print("Run evaluations first, then run this analyzer.")
        print("\nTo see the guide for running evaluations:")
        print("  python grid_analyzer.py --show-guide")
        return
    
    # Print comparison table
    print_comparison_table(results)
    
    # Print strategy summary
    print_strategy_summary(results)
    
    # Print chunk size summary
    print_chunk_size_summary(results)
    
    # Print recommendations
    print_recommendations(results)
    
    # Export to CSV if requested
    if args.export_csv:
        export_to_csv(results, args.export_csv)
    
    print("\n" + "=" * 80)
    print("Analysis complete!")
    print("=" * 80)


if __name__ == "__main__":
    main()
