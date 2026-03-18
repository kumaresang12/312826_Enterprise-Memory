"""
Metrics Tracker Module

Tracks all performance metrics:
- Latency (time taken for operations)
- Token usage
- Cost estimation
- Retrieval quality metrics
"""

import time
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, field
from datetime import datetime
import json


# Cohere embed-multilingual-v3 pricing (as of 2024)
# https://cohere.com/pricing or AWS Bedrock pricing
COHERE_PRICING = {
    "embed-multilingual-v3": {
        "input_tokens_per_1k": 0.0001,  # $0.0001 per 1K tokens
    }
}


@dataclass
class OperationMetrics:
    """Metrics for a single operation."""
    operation: str
    start_time: float = 0.0
    end_time: float = 0.0
    latency_ms: float = 0.0
    tokens_used: int = 0
    cost_usd: float = 0.0
    details: Dict[str, Any] = field(default_factory=dict)
    
    def complete(self, tokens: int = 0):
        """Mark operation as complete and calculate metrics."""
        self.end_time = time.time()
        self.latency_ms = (self.end_time - self.start_time) * 1000
        self.tokens_used = tokens
        self.cost_usd = self._calculate_cost(tokens)
    
    def _calculate_cost(self, tokens: int) -> float:
        """Calculate cost based on token usage."""
        price_per_1k = COHERE_PRICING["embed-multilingual-v3"]["input_tokens_per_1k"]
        return (tokens / 1000) * price_per_1k
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "operation": self.operation,
            "latency_ms": round(self.latency_ms, 2),
            "tokens_used": self.tokens_used,
            "cost_usd": round(self.cost_usd, 6),
            "details": self.details
        }


@dataclass
class SessionMetrics:
    """Aggregated metrics for a session/run."""
    session_id: str
    strategy: str
    model: str = "cohere.embed-multilingual-v3"
    start_time: datetime = field(default_factory=datetime.now)
    
    # Configuration
    chunk_size: int = 0  # Target chunk size in tokens
    chunk_overlap: int = 0  # Overlap in tokens
    
    # Ingestion metrics
    ingestion_latency_ms: float = 0.0
    chunking_latency_ms: float = 0.0
    embedding_latency_ms: float = 0.0
    storage_latency_ms: float = 0.0
    
    # Token metrics
    total_tokens: int = 0
    document_tokens: int = 0
    query_tokens: int = 0
    
    # Cost
    total_cost_usd: float = 0.0
    
    # Document stats
    num_chunks: int = 0
    avg_chunk_size_tokens: int = 0
    
    # Search metrics
    search_latency_ms: float = 0.0
    num_searches: int = 0
    
    # Quality metrics (from evaluation)
    precision: float = 0.0
    recall: float = 0.0
    f1_score: float = 0.0
    mrr: float = 0.0
    ndcg: float = 0.0
    
    # Operations log
    operations: List[OperationMetrics] = field(default_factory=list)
    
    def add_operation(self, op: OperationMetrics):
        """Add an operation and update totals."""
        self.operations.append(op)
        self.total_tokens += op.tokens_used
        self.total_cost_usd += op.cost_usd
    
    def summary(self) -> Dict[str, Any]:
        """Get summary of all metrics."""
        return {
            "session_id": self.session_id,
            "strategy": self.strategy,
            "model": self.model,
            "timestamp": self.start_time.isoformat(),
            
            "configuration": {
                "chunk_size": self.chunk_size,
                "chunk_overlap": self.chunk_overlap,
            },
            
            "latency": {
                "total_ingestion_ms": round(self.ingestion_latency_ms, 2),
                "chunking_ms": round(self.chunking_latency_ms, 2),
                "embedding_ms": round(self.embedding_latency_ms, 2),
                "storage_ms": round(self.storage_latency_ms, 2),
                "avg_search_ms": round(self.search_latency_ms / max(1, self.num_searches), 2),
            },
            
            "tokens": {
                "total": self.total_tokens,
                "document_embedding": self.document_tokens,
                "query_embedding": self.query_tokens,
            },
            
            "cost": {
                "total_usd": round(self.total_cost_usd, 6),
                "per_1k_chunks_usd": round(self.total_cost_usd / max(1, self.num_chunks) * 1000, 4),
            },
            
            "chunks": {
                "total_chunks": self.num_chunks,
                "chunk_size_config": self.chunk_size,
                "avg_tokens_per_chunk": self.avg_chunk_size_tokens,
            },
            
            "quality": {
                "precision": round(self.precision, 4),
                "recall": round(self.recall, 4),
                "f1_score": round(self.f1_score, 4),
                "mrr": round(self.mrr, 4),
                "ndcg": round(self.ndcg, 4),
            },
            
            "operations_count": len(self.operations)
        }
    
    def print_summary(self):
        """Print formatted summary."""
        s = self.summary()
        
        print("\n" + "=" * 70)
        print(f"📊 METRICS SUMMARY")
        print("=" * 70)
        print(f"Session: {s['session_id']}")
        print(f"Strategy: {s['strategy']}")
        print(f"Model: {s['model']}")
        print(f"Chunk Size: {s['configuration']['chunk_size']} tokens")
        print(f"Chunk Overlap: {s['configuration']['chunk_overlap']} tokens")
        print(f"Time: {s['timestamp']}")
        
        print("\n⏱️  LATENCY")
        print("-" * 40)
        print(f"  Total Ingestion:    {s['latency']['total_ingestion_ms']:>10.2f} ms")
        print(f"    ├─ Chunking:      {s['latency']['chunking_ms']:>10.2f} ms")
        print(f"    ├─ Embedding:     {s['latency']['embedding_ms']:>10.2f} ms")
        print(f"    └─ Storage:       {s['latency']['storage_ms']:>10.2f} ms")
        print(f"  Avg Search:         {s['latency']['avg_search_ms']:>10.2f} ms")
        
        print("\n🔢 TOKENS")
        print("-" * 40)
        print(f"  Total Tokens:       {s['tokens']['total']:>10,}")
        print(f"  Document Tokens:    {s['tokens']['document_embedding']:>10,}")
        print(f"  Query Tokens:       {s['tokens']['query_embedding']:>10,}")
        
        print("\n💰 COST (USD)")
        print("-" * 40)
        print(f"  Total Cost:         ${s['cost']['total_usd']:>10.6f}")
        print(f"  Per 1K Chunks:      ${s['cost']['per_1k_chunks_usd']:>10.4f}")
        
        print("\n📦 CHUNKS")
        print("-" * 40)
        print(f"  Total Chunks:       {s['chunks']['total_chunks']:>10,}")
        print(f"  Avg Tokens/Chunk:   {s['chunks']['avg_tokens_per_chunk']:>10}")
        
        print("\n✅ QUALITY METRICS")
        print("-" * 40)
        print(f"  Precision:          {s['quality']['precision']:>10.4f}")
        print(f"  Recall:             {s['quality']['recall']:>10.4f}")
        print(f"  F1 Score:           {s['quality']['f1_score']:>10.4f}")
        print(f"  MRR:                {s['quality']['mrr']:>10.4f}")
        print(f"  NDCG:               {s['quality']['ndcg']:>10.4f}")
        
        print("\n" + "=" * 70)
    
    def save_to_file(self, filepath: str):
        """Save metrics to JSON file."""
        with open(filepath, 'w') as f:
            json.dump(self.summary(), f, indent=2)
        print(f"[Metrics] Saved to {filepath}")


class MetricsTracker:
    """
    Context manager and utility for tracking metrics.
    
    Usage:
        tracker = MetricsTracker("recursive", "cohere.embed-multilingual-v3", chunk_size=200)
        
        with tracker.track("chunking") as op:
            chunks = chunker.chunk(text)
            op.details["num_chunks"] = len(chunks)
        
        with tracker.track("embedding", tokens=1000) as op:
            embeddings = model.encode(texts)
        
        tracker.print_summary()
    """
    
    def __init__(
        self, 
        strategy: str, 
        model: str = "cohere.embed-multilingual-v3",
        chunk_size: int = 200,
        chunk_overlap: int = 50
    ):
        self.session = SessionMetrics(
            session_id=datetime.now().strftime("%Y%m%d_%H%M%S"),
            strategy=strategy,
            model=model,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap
        )
        self._current_op: Optional[OperationMetrics] = None
    
    def track(self, operation_name: str):
        """Context manager for tracking an operation."""
        return _OperationContext(self, operation_name)
    
    def start_operation(self, name: str) -> OperationMetrics:
        """Start tracking an operation."""
        op = OperationMetrics(operation=name, start_time=time.time())
        self._current_op = op
        return op
    
    def end_operation(self, tokens: int = 0, **details):
        """End current operation."""
        if self._current_op:
            self._current_op.complete(tokens)
            self._current_op.details.update(details)
            self.session.add_operation(self._current_op)
            
            # Update session metrics based on operation type
            self._update_session_metrics(self._current_op)
            
            self._current_op = None
    
    def _update_session_metrics(self, op: OperationMetrics):
        """Update session metrics based on operation."""
        if op.operation == "chunking":
            self.session.chunking_latency_ms = op.latency_ms
            self.session.num_chunks = op.details.get("num_chunks", 0)
            self.session.avg_chunk_size_tokens = op.details.get("avg_tokens", 0)
        
        elif op.operation == "embedding":
            self.session.embedding_latency_ms = op.latency_ms
            self.session.document_tokens = op.tokens_used
        
        elif op.operation == "storage":
            self.session.storage_latency_ms = op.latency_ms
        
        elif op.operation == "search":
            self.session.num_searches += 1
            self.session.search_latency_ms += op.latency_ms
            self.session.query_tokens += op.tokens_used
        
        elif op.operation == "ingestion":
            self.session.ingestion_latency_ms = op.latency_ms
    
    def set_quality_metrics(
        self,
        precision: float = 0.0,
        recall: float = 0.0,
        f1_score: float = 0.0,
        mrr: float = 0.0,
        ndcg: float = 0.0
    ):
        """Set quality metrics from evaluation."""
        self.session.precision = precision
        self.session.recall = recall
        self.session.f1_score = f1_score
        self.session.mrr = mrr
        self.session.ndcg = ndcg
    
    def get_summary(self) -> Dict[str, Any]:
        """Get metrics summary."""
        return self.session.summary()
    
    def print_summary(self):
        """Print formatted summary."""
        self.session.print_summary()
    
    def save(self, filepath: str):
        """Save metrics to file."""
        self.session.save_to_file(filepath)


class _OperationContext:
    """Context manager for operation tracking."""
    
    def __init__(self, tracker: MetricsTracker, operation_name: str):
        self.tracker = tracker
        self.operation_name = operation_name
        self.op: Optional[OperationMetrics] = None
        self.tokens = 0
        self.details = {}
    
    def __enter__(self):
        self.op = self.tracker.start_operation(self.operation_name)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.tracker.end_operation(self.tokens, **self.details)
        return False
    
    def set_tokens(self, tokens: int):
        """Set token count for this operation."""
        self.tokens = tokens
    
    def add_detail(self, key: str, value: Any):
        """Add detail to operation."""
        self.details[key] = value


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for text.
    Rough estimate: ~4 characters per token for English.
    """
    return len(text) // 4


def estimate_cost(tokens: int, model: str = "embed-multilingual-v3") -> float:
    """Estimate cost for token usage."""
    price_per_1k = COHERE_PRICING.get(model, {}).get("input_tokens_per_1k", 0.0001)
    return (tokens / 1000) * price_per_1k
