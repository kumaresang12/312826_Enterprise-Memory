"""
Evaluation Module

This module provides tools to measure retrieval accuracy and relevance:
- Precision, Recall, F1 Score
- Mean Reciprocal Rank (MRR)
- Normalized Discounted Cumulative Gain (NDCG)
- Hit Rate
- Custom relevance scoring
"""

from typing import List, Dict, Any, Optional, Callable, Tuple
from dataclasses import dataclass, field
import numpy as np
from collections import defaultdict
import json


@dataclass
class EvaluationQuery:
    """Represents a test query with expected results."""
    query: str
    query_type: str  # 'text', 'table', 'code', 'general'
    expected_chunks: List[str]  # List of expected chunk texts or keywords
    relevance_scores: List[float] = None  # Optional graded relevance
    metadata: Dict[str, Any] = None
    
    def __post_init__(self):
        if self.relevance_scores is None:
            self.relevance_scores = [1.0] * len(self.expected_chunks)
        if self.metadata is None:
            self.metadata = {}


@dataclass 
class RetrievalResult:
    """Represents a retrieved chunk."""
    text: str
    score: float
    rank: int
    chunk_type: str
    source: str
    metadata: Dict[str, Any] = None


@dataclass
class EvaluationResult:
    """Contains evaluation metrics for a single query."""
    query: str
    query_type: str
    metrics: Dict[str, float]
    retrieved_results: List[RetrievalResult]
    expected_chunks: List[str]
    matched_chunks: List[Tuple[str, str]]  # (expected, retrieved)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "query": self.query,
            "query_type": self.query_type,
            "metrics": self.metrics,
            "num_retrieved": len(self.retrieved_results),
            "num_expected": len(self.expected_chunks),
            "num_matched": len(self.matched_chunks)
        }


@dataclass
class StrategyEvaluation:
    """Evaluation results for a chunking strategy."""
    strategy_name: str
    query_results: List[EvaluationResult]
    aggregate_metrics: Dict[str, float] = field(default_factory=dict)
    
    def compute_aggregates(self):
        """Compute aggregate metrics across all queries."""
        if not self.query_results:
            return
        
        metrics_lists = defaultdict(list)
        
        for result in self.query_results:
            for metric, value in result.metrics.items():
                metrics_lists[metric].append(value)
        
        for metric, values in metrics_lists.items():
            self.aggregate_metrics[f"mean_{metric}"] = np.mean(values)
            self.aggregate_metrics[f"std_{metric}"] = np.std(values)
            self.aggregate_metrics[f"min_{metric}"] = np.min(values)
            self.aggregate_metrics[f"max_{metric}"] = np.max(values)


class RetrievalEvaluator:
    """
    Evaluator for measuring retrieval quality.
    
    Supports multiple metrics and comparison across chunking strategies.
    """
    
    def __init__(
        self,
        similarity_threshold: float = 0.7,
        use_fuzzy_matching: bool = True
    ):
        """
        Initialize the evaluator.
        
        Args:
            similarity_threshold: Threshold for considering a match
            use_fuzzy_matching: Use fuzzy text matching
        """
        self.similarity_threshold = similarity_threshold
        self.use_fuzzy_matching = use_fuzzy_matching
    
    def evaluate_query(
        self,
        query: EvaluationQuery,
        retrieved_results: List[RetrievalResult],
        k: int = 5
    ) -> EvaluationResult:
        """
        Evaluate retrieval for a single query.
        
        Args:
            query: The evaluation query with expected results
            retrieved_results: Retrieved chunks from the system
            k: Number of top results to consider
        
        Returns:
            EvaluationResult with all metrics
        """
        # Limit to top k
        top_k = retrieved_results[:k]
        
        # Find matches
        matches = self._find_matches(
            query.expected_chunks,
            [r.text for r in top_k]
        )
        
        # Calculate metrics
        metrics = {}
        
        # Precision@k
        metrics["precision_at_k"] = self._precision_at_k(
            query.expected_chunks, top_k, matches
        )
        
        # Recall@k
        metrics["recall_at_k"] = self._recall_at_k(
            query.expected_chunks, top_k, matches
        )
        
        # F1@k
        p = metrics["precision_at_k"]
        r = metrics["recall_at_k"]
        metrics["f1_at_k"] = 2 * p * r / (p + r) if (p + r) > 0 else 0.0
        
        # MRR
        metrics["mrr"] = self._mean_reciprocal_rank(
            query.expected_chunks, top_k
        )
        
        # NDCG
        metrics["ndcg_at_k"] = self._ndcg_at_k(
            query.expected_chunks,
            query.relevance_scores,
            top_k,
            k
        )
        
        # Hit Rate (at least one match)
        metrics["hit_rate"] = 1.0 if len(matches) > 0 else 0.0
        
        # Average retrieval score
        if top_k:
            metrics["avg_retrieval_score"] = np.mean([r.score for r in top_k])
        else:
            metrics["avg_retrieval_score"] = 0.0
        
        return EvaluationResult(
            query=query.query,
            query_type=query.query_type,
            metrics=metrics,
            retrieved_results=top_k,
            expected_chunks=query.expected_chunks,
            matched_chunks=matches
        )
    
    def evaluate_strategy(
        self,
        strategy_name: str,
        queries: List[EvaluationQuery],
        search_func: Callable[[str], List[RetrievalResult]],
        k: int = 5
    ) -> StrategyEvaluation:
        """
        Evaluate a chunking strategy across multiple queries.
        
        Args:
            strategy_name: Name of the strategy
            queries: List of test queries
            search_func: Function that performs search and returns results
            k: Number of top results to consider
        
        Returns:
            StrategyEvaluation with all results
        """
        results = []
        
        for query in queries:
            retrieved = search_func(query.query)
            result = self.evaluate_query(query, retrieved, k)
            results.append(result)
        
        eval_result = StrategyEvaluation(
            strategy_name=strategy_name,
            query_results=results
        )
        eval_result.compute_aggregates()
        
        return eval_result
    
    def compare_strategies(
        self,
        strategies: Dict[str, Callable[[str], List[RetrievalResult]]],
        queries: List[EvaluationQuery],
        k: int = 5
    ) -> Dict[str, StrategyEvaluation]:
        """
        Compare multiple chunking strategies.
        
        Args:
            strategies: Dictionary mapping strategy names to search functions
            queries: List of test queries
            k: Number of top results
        
        Returns:
            Dictionary of evaluation results per strategy
        """
        results = {}
        
        for name, search_func in strategies.items():
            print(f"\n[Evaluator] Evaluating strategy: {name}")
            results[name] = self.evaluate_strategy(name, queries, search_func, k)
            
            # Print summary
            self._print_strategy_summary(results[name])
        
        return results
    
    def _find_matches(
        self,
        expected: List[str],
        retrieved: List[str]
    ) -> List[Tuple[str, str]]:
        """Find matching pairs between expected and retrieved."""
        matches = []
        used_retrieved = set()
        
        for exp in expected:
            for i, ret in enumerate(retrieved):
                if i in used_retrieved:
                    continue
                
                if self._is_match(exp, ret):
                    matches.append((exp, ret))
                    used_retrieved.add(i)
                    break
        
        return matches
    
    def _is_match(self, expected: str, retrieved: str) -> bool:
        """Check if retrieved text matches expected."""
        expected_lower = expected.lower().strip()
        retrieved_lower = retrieved.lower().strip()
        
        # Exact match
        if expected_lower == retrieved_lower:
            return True
        
        # Substring match
        if expected_lower in retrieved_lower or retrieved_lower in expected_lower:
            return True
        
        # Fuzzy matching using token overlap
        if self.use_fuzzy_matching:
            similarity = self._token_similarity(expected_lower, retrieved_lower)
            return similarity >= self.similarity_threshold
        
        return False
    
    def _token_similarity(self, text1: str, text2: str) -> float:
        """Calculate token-based similarity."""
        tokens1 = set(text1.split())
        tokens2 = set(text2.split())
        
        if not tokens1 or not tokens2:
            return 0.0
        
        intersection = tokens1 & tokens2
        union = tokens1 | tokens2
        
        return len(intersection) / len(union) if union else 0.0
    
    def _precision_at_k(
        self,
        expected: List[str],
        retrieved: List[RetrievalResult],
        matches: List[Tuple[str, str]]
    ) -> float:
        """Calculate Precision@k."""
        if not retrieved:
            return 0.0
        return len(matches) / len(retrieved)
    
    def _recall_at_k(
        self,
        expected: List[str],
        retrieved: List[RetrievalResult],
        matches: List[Tuple[str, str]]
    ) -> float:
        """Calculate Recall@k."""
        if not expected:
            return 0.0
        return len(matches) / len(expected)
    
    def _mean_reciprocal_rank(
        self,
        expected: List[str],
        retrieved: List[RetrievalResult]
    ) -> float:
        """Calculate Mean Reciprocal Rank."""
        for i, result in enumerate(retrieved, 1):
            for exp in expected:
                if self._is_match(exp, result.text):
                    return 1.0 / i
        return 0.0
    
    def _ndcg_at_k(
        self,
        expected: List[str],
        relevance_scores: List[float],
        retrieved: List[RetrievalResult],
        k: int
    ) -> float:
        """Calculate Normalized Discounted Cumulative Gain."""
        # Create relevance mapping
        relevance_map = dict(zip(expected, relevance_scores))
        
        # Calculate DCG
        dcg = 0.0
        for i, result in enumerate(retrieved[:k], 1):
            rel = 0.0
            for exp, score in relevance_map.items():
                if self._is_match(exp, result.text):
                    rel = score
                    break
            dcg += rel / np.log2(i + 1)
        
        # Calculate IDCG (ideal DCG)
        sorted_relevance = sorted(relevance_scores, reverse=True)[:k]
        idcg = sum(
            rel / np.log2(i + 2) 
            for i, rel in enumerate(sorted_relevance)
        )
        
        return dcg / idcg if idcg > 0 else 0.0
    
    def _print_strategy_summary(self, eval_result: StrategyEvaluation):
        """Print summary of strategy evaluation."""
        print(f"\n{'='*60}")
        print(f"Strategy: {eval_result.strategy_name}")
        print(f"Queries evaluated: {len(eval_result.query_results)}")
        print(f"\nAggregate Metrics:")
        print(f"{'='*60}")
        
        for metric, value in eval_result.aggregate_metrics.items():
            if metric.startswith("mean_"):
                metric_name = metric.replace("mean_", "")
                std_key = f"std_{metric_name}"
                std_val = eval_result.aggregate_metrics.get(std_key, 0)
                print(f"  {metric_name}: {value:.4f} (±{std_val:.4f})")


class EvaluationReportGenerator:
    """Generate detailed evaluation reports."""
    
    def __init__(self, evaluator: RetrievalEvaluator):
        self.evaluator = evaluator
    
    def generate_report(
        self,
        strategy_results: Dict[str, StrategyEvaluation],
        output_path: Optional[str] = None
    ) -> str:
        """
        Generate a comprehensive evaluation report.
        
        Args:
            strategy_results: Results from strategy comparison
            output_path: Optional path to save report
        
        Returns:
            Report as string
        """
        lines = []
        lines.append("=" * 80)
        lines.append("RETRIEVAL EVALUATION REPORT")
        lines.append("=" * 80)
        lines.append("")
        
        # Summary table
        lines.append("## Summary Comparison")
        lines.append("-" * 80)
        
        headers = ["Strategy", "Mean Precision", "Mean Recall", "Mean F1", "Mean MRR", "Mean NDCG"]
        header_line = " | ".join(f"{h:^15}" for h in headers)
        lines.append(header_line)
        lines.append("-" * len(header_line))
        
        for strategy_name, result in strategy_results.items():
            agg = result.aggregate_metrics
            row = [
                strategy_name[:15],
                f"{agg.get('mean_precision_at_k', 0):.4f}",
                f"{agg.get('mean_recall_at_k', 0):.4f}",
                f"{agg.get('mean_f1_at_k', 0):.4f}",
                f"{agg.get('mean_mrr', 0):.4f}",
                f"{agg.get('mean_ndcg_at_k', 0):.4f}"
            ]
            lines.append(" | ".join(f"{v:^15}" for v in row))
        
        lines.append("")
        
        # Per-strategy details
        for strategy_name, result in strategy_results.items():
            lines.append(f"\n## Strategy: {strategy_name}")
            lines.append("-" * 80)
            
            # By query type
            by_type = defaultdict(list)
            for qr in result.query_results:
                by_type[qr.query_type].append(qr)
            
            for query_type, queries in by_type.items():
                lines.append(f"\n### Query Type: {query_type}")
                avg_metrics = defaultdict(list)
                
                for q in queries:
                    for m, v in q.metrics.items():
                        avg_metrics[m].append(v)
                
                for m, values in avg_metrics.items():
                    lines.append(f"  {m}: {np.mean(values):.4f}")
        
        report = "\n".join(lines)
        
        if output_path:
            with open(output_path, 'w') as f:
                f.write(report)
            print(f"[Report] Saved to {output_path}")
        
        return report
    
    def generate_json_report(
        self,
        strategy_results: Dict[str, StrategyEvaluation],
        output_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Generate JSON-formatted evaluation report.
        
        Args:
            strategy_results: Results from strategy comparison
            output_path: Optional path to save JSON report
        
        Returns:
            Report as dictionary
        """
        report = {
            "strategies": {}
        }
        
        for strategy_name, result in strategy_results.items():
            report["strategies"][strategy_name] = {
                "aggregate_metrics": result.aggregate_metrics,
                "query_results": [qr.to_dict() for qr in result.query_results]
            }
        
        if output_path:
            with open(output_path, 'w') as f:
                json.dump(report, f, indent=2)
            print(f"[Report] JSON saved to {output_path}")
        
        return report


# Pre-defined test queries for different content types
def create_sample_test_queries() -> List[EvaluationQuery]:
    """
    Create sample test queries for evaluation.
    
    Returns:
        List of EvaluationQuery objects
    """
    return [
        EvaluationQuery(
            query="What are the main features of the system?",
            query_type="text",
            expected_chunks=["features", "functionality", "capabilities"],
            relevance_scores=[1.0, 0.8, 0.6]
        ),
        EvaluationQuery(
            query="Show me the configuration settings",
            query_type="table",
            expected_chunks=["configuration", "settings", "parameters"],
            relevance_scores=[1.0, 0.9, 0.7]
        ),
        EvaluationQuery(
            query="How do I implement the API function?",
            query_type="code",
            expected_chunks=["def ", "function", "import"],
            relevance_scores=[1.0, 0.8, 0.6]
        ),
        EvaluationQuery(
            query="What is the installation process?",
            query_type="text",
            expected_chunks=["install", "setup", "requirements"],
            relevance_scores=[1.0, 0.9, 0.8]
        ),
        EvaluationQuery(
            query="Show the database schema",
            query_type="table",
            expected_chunks=["table", "column", "field"],
            relevance_scores=[1.0, 0.85, 0.7]
        )
    ]
