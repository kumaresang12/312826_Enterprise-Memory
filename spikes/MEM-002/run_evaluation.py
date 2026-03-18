"""
Simple Runner - Run one strategy and get ALL metrics

This is the SIMPLIFIED script that:
1. Chunks your document with ONE strategy
2. Generates embeddings with Cohere
3. Stores in Milvus
4. Runs test queries
5. Shows ALL metrics: latency, tokens, cost, quality

Usage:
    python run_evaluation.py --file document.docx --strategy recursive
"""

import os
import sys
import time
import argparse
import json
from datetime import datetime
from typing import List, Dict, Any

# Load .env file if exists
try:
    from dotenv import load_dotenv
    load_dotenv()
    print("[init] Loaded .env file")
except ImportError:
    pass

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.document_processor import DocumentProcessor
from src.chunking_strategies import get_chunker
from src.cohere_embeddings import CohereEmbeddings
from src.milvus_store import MilvusVectorStore
from src.metrics_tracker import MetricsTracker, estimate_tokens


def run_evaluation(
    file_path: str,
    strategy: str = "recursive",
    chunk_size: int = 200,
    chunk_overlap: int = 50,
    test_queries: List[str] = None,
    milvus_host: str = "localhost",
    milvus_port: str = "19530",
    aws_region: str = "us-east-1"
) -> Dict[str, Any]:
    """
    Run complete evaluation pipeline and return all metrics.
    
    Args:
        file_path: Path to .docx document
        strategy: Chunking strategy (fixed, recursive, semantic, paragraph, sliding_window, code_aware)
        chunk_size: Tokens per chunk
        chunk_overlap: Overlap tokens
        test_queries: List of test questions (uses defaults if None)
        milvus_host: Milvus host
        milvus_port: Milvus port
        aws_region: AWS region for Bedrock
    
    Returns:
        Dictionary with all metrics
    """
    
    # Default test queries if none provided
    if test_queries is None:
        test_queries = [
            "What are the main features?",
            "How do I install or setup?",
            "What are the configuration options?",
            "Show me code examples",
            "What are the requirements?"
        ]
    
    # Initialize tracker with chunk configuration
    tracker = MetricsTracker(
        strategy=strategy, 
        model="cohere.embed-multilingual-v3",
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap
    )
    
    print("\n" + "=" * 70)
    print("🚀 STARTING EVALUATION PIPELINE")
    print("=" * 70)
    print(f"📄 Document: {file_path}")
    print(f"📊 Strategy: {strategy}")
    print(f"📏 Chunk Size: {chunk_size} tokens")
    print(f"🔄 Overlap: {chunk_overlap} tokens")
    print(f"❓ Test Queries: {len(test_queries)}")
    print("=" * 70)
    
    # Track total ingestion time
    ingestion_start = time.time()
    
    # ========== STEP 1: DOCUMENT PROCESSING ==========
    print("\n[1/5] 📖 Processing document...")
    doc_processor = DocumentProcessor(detect_code=True)
    content_blocks = doc_processor.process_document(file_path)
    full_text = "\n\n".join(block.content for block in content_blocks)
    
    # ========== STEP 2: CHUNKING ==========
    print(f"\n[2/5] ✂️  Chunking with '{strategy}' strategy...")
    
    with tracker.track("chunking") as op:
        chunker = get_chunker(strategy=strategy, chunk_size=chunk_size, overlap=chunk_overlap)
        all_chunks = []
        
        print(f"    Processing {len(content_blocks)} content blocks...")
        for i, block in enumerate(content_blocks):
            block_tokens = len(block.content) // 4
            chunks = chunker.chunk(block.content, block.content_type.value)
            print(f"      Block {i+1} ({block.content_type.value}, ~{block_tokens} tokens) → {len(chunks)} chunks")
            all_chunks.extend(chunks)
        
        # Calculate token stats
        chunk_texts = [c.text for c in all_chunks]
        total_chunk_tokens = sum(estimate_tokens(t) for t in chunk_texts)
        avg_tokens = total_chunk_tokens // len(all_chunks) if all_chunks else 0
        
        op.add_detail("num_chunks", len(all_chunks))
        op.add_detail("avg_tokens", avg_tokens)
        op.add_detail("total_tokens", total_chunk_tokens)
    
    print(f"    ✓ Created {len(all_chunks)} chunks")
    print(f"    ✓ Avg tokens per chunk: {avg_tokens}")
    
    # ========== STEP 3: EMBEDDING GENERATION ==========
    print("\n[3/5] 🧠 Generating embeddings with Cohere...")
    
    embeddings_client = CohereEmbeddings(region_name=aws_region)
    
    with tracker.track("embedding") as op:
        embeddings = embeddings_client.encode_documents(chunk_texts)
        doc_tokens = sum(estimate_tokens(t) for t in chunk_texts)
        op.set_tokens(doc_tokens)
        op.add_detail("num_embeddings", len(embeddings))
    
    print(f"    ✓ Generated {len(embeddings)} embeddings")
    print(f"    ✓ Tokens used: {doc_tokens:,}")
    
    # ========== STEP 4: MILVUS STORAGE ==========
    print("\n[4/5] 💾 Storing in Milvus...")
    
    collection_name = f"eval_{strategy}_{datetime.now().strftime('%H%M%S')}"
    
    with tracker.track("storage") as op:
        vector_store = MilvusVectorStore(
            collection_name=collection_name,
            embedding_dim=1024,
            host=milvus_host,
            port=milvus_port
        )
        vector_store.connect()
        vector_store.create_collection(drop_existing=True)
        
        # Prepare data
        sources = [file_path] * len(all_chunks)
        chunk_types = [c.chunk_type for c in all_chunks]
        strategies = [strategy] * len(all_chunks)
        chunk_indices = list(range(len(all_chunks)))
        metadata_list = [c.metadata for c in all_chunks]
        
        vector_store.insert(
            embeddings=embeddings,
            texts=chunk_texts,
            sources=sources,
            chunk_types=chunk_types,
            strategies=strategies,
            chunk_indices=chunk_indices,
            metadata_list=metadata_list
        )
        op.add_detail("collection", collection_name)
    
    print(f"    ✓ Stored in collection: {collection_name}")
    
    # Calculate total ingestion time
    tracker.session.ingestion_latency_ms = (time.time() - ingestion_start) * 1000
    
    # ========== STEP 5: SEARCH & EVALUATION ==========
    print("\n[5/5] 🔍 Running test queries...")
    
    search_results = []
    total_hits = 0
    query_tokens_total = 0
    
    for i, query in enumerate(test_queries, 1):
        with tracker.track("search") as op:
            # Generate query embedding
            query_embedding = embeddings_client.encode_query(query)
            query_tokens = estimate_tokens(query)
            query_tokens_total += query_tokens
            op.set_tokens(query_tokens)
            
            # Search
            results = vector_store.search(query_embedding, top_k=5)
            
            op.add_detail("query", query)
            op.add_detail("num_results", len(results))
            op.add_detail("top_score", results[0].score if results else 0)
        
        # Track results
        if results:
            total_hits += 1
            search_results.append({
                "query": query,
                "top_score": results[0].score,
                "num_results": len(results),
                "all_results": [{"rank": j+1, "score": r.score, "text": r.text} for j, r in enumerate(results)]
            })
        
        print(f"    Query {i}: '{query[:40]}...' → Score: {results[0].score:.4f}" if results else f"    Query {i}: No results")
    
    # Calculate quality metrics (simplified)
    hit_rate = total_hits / len(test_queries) if test_queries else 0
    avg_score = sum(r["top_score"] for r in search_results) / len(search_results) if search_results else 0
    
    # Set quality metrics
    tracker.set_quality_metrics(
        precision=avg_score,  # Using avg score as proxy
        recall=hit_rate,
        f1_score=2 * avg_score * hit_rate / (avg_score + hit_rate) if (avg_score + hit_rate) > 0 else 0,
        mrr=avg_score,  # Simplified
        ndcg=avg_score  # Simplified
    )
    
    # ========== CLEANUP ==========
    print("\n[Cleanup] Dropping test collection...")
    vector_store.drop_collection()
    
    # ========== PRINT RESULTS ==========
    tracker.print_summary()
    
    # Save to file
    output_file = f"metrics_{strategy}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    tracker.save(output_file)
    
    # Also print search results
    print("\n" + "=" * 70)
    print("🔍 SEARCH RESULTS DETAIL - What the model found")
    print("=" * 70)
    for i, r in enumerate(search_results, 1):
        print(f"\n{'─' * 70}")
        print(f"❓ QUERY {i}: {r['query']}")
        print(f"{'─' * 70}")
        print(f"Found {r['num_results']} results. Showing all:\n")
        
        for result in r['all_results']:
            print(f"  📌 Rank #{result['rank']} (Score: {result['score']:.4f})")
            print(f"     Content: {result['text'][:200]}...")
            print()
    
    return tracker.get_summary()


def compare_all_strategies(
    file_path: str,
    strategies: List[str] = None,
    chunk_sizes: List[int] = None,
    **kwargs
) -> Dict[str, Dict]:
    """
    Run evaluation for multiple strategies and chunk sizes - Grid Search.
    
    Args:
        file_path: Path to document
        strategies: List of strategies to compare (default: all 6)
        chunk_sizes: List of chunk sizes to test (default: [100, 200, 300])
        **kwargs: Additional arguments for run_evaluation
    
    Returns:
        Dictionary with results for each combination
    """
    if strategies is None:
        strategies = ["fixed", "recursive", "semantic", "paragraph", "sliding_window", "code_aware", "markdown_header", "parent_child"]
    
    if chunk_sizes is None:
        chunk_sizes = [100, 200, 300]  # Test multiple sizes
    
    all_results = {}
    comparison_table = []
    
    print("\n" + "=" * 80)
    print("🔬 GRID SEARCH: Testing all Strategy + Chunk Size combinations")
    print("=" * 80)
    print(f"📄 Document: {file_path}")
    print(f"📊 Strategies: {strategies}")
    print(f"📏 Chunk Sizes: {chunk_sizes}")
    print(f"🧪 Total Combinations: {len(strategies) * len(chunk_sizes)}")
    print("=" * 80)
    
    for chunk_size in chunk_sizes:
        for strategy in strategies:
            combo_name = f"{strategy}_cs{chunk_size}"
            print(f"\n{'─' * 60}")
            print(f"Testing: {strategy} with chunk_size={chunk_size}")
            print(f"{'─' * 60}")
            
            try:
                result = run_evaluation(
                    file_path=file_path,
                    strategy=strategy,
                    chunk_size=chunk_size,
                    **kwargs
                )
                all_results[combo_name] = result
                
                # Extract key metrics for comparison
                comparison_table.append({
                    "strategy": strategy,
                    "chunk_size": chunk_size,
                    "num_chunks": result.get("chunks", {}).get("total_chunks", 0),
                    "precision": result.get("quality", {}).get("precision", 0),
                    "recall": result.get("quality", {}).get("recall", 0),
                    "f1_score": result.get("quality", {}).get("f1_score", 0),
                    "total_tokens": result.get("tokens", {}).get("total", 0),
                    "cost_usd": result.get("cost", {}).get("total_usd", 0),
                    "search_latency_ms": result.get("latency", {}).get("avg_search_ms", 0)
                })
                
            except Exception as e:
                print(f"    ❌ Error: {e}")
                all_results[combo_name] = {"error": str(e)}
    
    # Print comparison table sorted by precision (best first)
    print("\n" + "=" * 100)
    print("📊 GRID SEARCH RESULTS - Sorted by Precision (Best First)")
    print("=" * 100)
    
    # Sort by precision descending
    comparison_table.sort(key=lambda x: x["precision"], reverse=True)
    
    print(f"\n{'Strategy':<15} {'ChunkSize':<10} {'Chunks':<8} {'Precision':<10} {'Recall':<8} {'F1':<8} {'Tokens':<8} {'Cost':<10} {'Latency':<10}")
    print("─" * 100)
    
    for row in comparison_table:
        print(f"{row['strategy']:<15} {row['chunk_size']:<10} {row['num_chunks']:<8} {row['precision']:<10.4f} {row['recall']:<8.2f} {row['f1_score']:<8.4f} {row['total_tokens']:<8} ${row['cost_usd']:<9.6f} {row['search_latency_ms']:<10.1f}ms")
    
    # Recommend best
    if comparison_table:
        best = comparison_table[0]
        print(f"\n{'=' * 100}")
        print(f"🏆 RECOMMENDED: {best['strategy']} with chunk_size={best['chunk_size']}")
        print(f"   Precision: {best['precision']:.4f} | F1: {best['f1_score']:.4f} | Cost: ${best['cost_usd']:.6f}")
        print(f"{'=' * 100}")
    
    # Save full results
    output_file = f"grid_search_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(output_file, 'w') as f:
        json.dump({
            "comparison_table": comparison_table,
            "all_results": all_results
        }, f, indent=2, default=str)
    print(f"\n[GridSearch] Full results saved to {output_file}")
    
    return all_results


def main():
    parser = argparse.ArgumentParser(
        description="Run chunking evaluation with full metrics",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    # Run single strategy
    python run_evaluation.py --file document.docx --strategy recursive
    
    # Compare all strategies with GRID SEARCH (tests multiple chunk sizes)
    python run_evaluation.py --file document.docx --compare
    
    # Custom test queries
    python run_evaluation.py --file document.docx --queries "What is X?" "How to Y?"
    
    # Specify chunk sizes for grid search
    python run_evaluation.py --file document.docx --compare --chunk-sizes 100 200 300
        """
    )
    
    parser.add_argument("--file", "-f", required=True, help="Path to document file (.docx, .pdf, .txt)")
    parser.add_argument(
        "--strategy", "-s",
        default="recursive",
        choices=["fixed", "recursive", "semantic", "paragraph", "sliding_window", "code_aware", "markdown_header", "parent_child"],
        help="Chunking strategy"
    )
    parser.add_argument("--compare", "-c", action="store_true", help="Grid search: compare all strategies with multiple chunk sizes")
    parser.add_argument("--chunk-size", type=int, default=200, help="Chunk size in tokens (for single strategy)")
    parser.add_argument("--chunk-sizes", type=int, nargs="+", default=[100, 200, 300], help="Chunk sizes to test (for --compare)")
    parser.add_argument("--overlap", type=int, default=50, help="Overlap in tokens")
    parser.add_argument("--queries", "-q", nargs="+", help="Custom test queries")
    parser.add_argument("--host", default="localhost", help="Milvus host")
    parser.add_argument("--port", default="19530", help="Milvus port")
    parser.add_argument("--region", default="us-east-1", help="AWS region")
    
    args = parser.parse_args()
    
    if args.compare:
        compare_all_strategies(
            file_path=args.file,
            chunk_sizes=args.chunk_sizes,
            chunk_overlap=args.overlap,
            test_queries=args.queries,
            milvus_host=args.host,
            milvus_port=args.port,
            aws_region=args.region
        )
    else:
        run_evaluation(
            file_path=args.file,
            strategy=args.strategy,
            chunk_size=args.chunk_size,
            chunk_overlap=args.overlap,
            test_queries=args.queries,
            milvus_host=args.host,
            milvus_port=args.port,
            aws_region=args.region
        )


if __name__ == "__main__":
    main()
