"""
Deduplication and diversity-selection utilities for retrieval results.

- ExactDeduplicator: Fast text-based matching (O(n))
- SemanticDeduplicator: Embedding-based similarity threshold (O(n^2))
- HybridDeduplicator: Exact then semantic (legacy pipeline)
- mmr_select: Maximal Marginal Relevance selection — balances relevance and diversity (O(n*k))

"""

import logging
import re
from typing import List, Optional, Tuple, Dict, Any
import numpy as np
from src.reinvention_ai_enterprise_memory.models.retrieval import ChunkResult

logger = logging.getLogger(__name__)

# Default balance between relevance (1.0) and diversity (0.0) for MMR
# selection. 0.8 is conservative. It favours relevance, mild diversity.
# Imported by app.py for the cache key so the two stay in sync.
MMR_LAMBDA_DEFAULT = 0.8


class ExactDeduplicator:
    """Remove chunks with identical normalized text content."""

    @staticmethod
    def normalize_text(text: str) -> str:
        """
        Normalize text for exact comparison.

        Normalization steps:
        1. Convert to lowercase
        2. Strip leading/trailing whitespace
        3. Collapse multiple whitespace to single space
        4. Remove common punctuation variations

        Args:
            text: Raw chunk text

        Returns:
            Normalized text for comparison
        """
        if not text:
            return ""

        # Convert to lowercase
        normalized = text.lower()
        # Strip leading/trailing whitespace
        normalized = normalized.strip()
        # Collapse multiple whitespace (including newlines) to single space
        normalized = re.sub(r'\s+', ' ', normalized)

        return normalized

    @staticmethod
    def deduplicate(chunks: List[ChunkResult]) -> Tuple[List[ChunkResult], Dict[str, Any]]:
        """
        Remove chunks with identical normalized text.

        When duplicates are found, keeps the chunk with:
        1. Highest similarity score (primary)
        2. If tied, earliest in list (original ranking order)

        Args:
            chunks: List of chunk results to deduplicate

        Returns:
            Tuple of (deduplicated_chunks, stats_dict)
        """
        if not chunks:
            return [], {
                "exact_duplicates_removed": 0,
            }

        original_count = len(chunks)
        seen_texts: Dict[str, ChunkResult] = {}  # normalized_text -> best ChunkResult
        deduplicated = []
        duplicates_removed = 0

        for chunk in chunks:
            normalized_text = ExactDeduplicator.normalize_text(chunk.chunk_text)

            if not normalized_text:
                # Keep empty chunks (shouldn't happen but handle gracefully)
                deduplicated.append(chunk)
                continue

            if normalized_text not in seen_texts:
                # First occurrence - keep it
                seen_texts[normalized_text] = chunk
                deduplicated.append(chunk)
            else:
                # Duplicate found - compare scores
                existing_chunk = seen_texts[normalized_text]

                if chunk.similarity_percentage > existing_chunk.similarity_percentage:
                    # Replace with higher-scored chunk
                    deduplicated.remove(existing_chunk)
                    deduplicated.append(chunk)
                    seen_texts[normalized_text] = chunk
                    logger.debug(
                        f"Replaced exact duplicate {existing_chunk.chunk_id} "
                        f"(score {existing_chunk.similarity_percentage:.2f}%) "
                        f"with {chunk.chunk_id} (score {chunk.similarity_percentage:.2f}%)"
                    )
                else:
                    # Keep existing higher-scored chunk
                    duplicates_removed += 1
                    logger.debug(
                        f"Removed exact duplicate {chunk.chunk_id} "
                        f"(score {chunk.similarity_percentage:.2f}%) - "
                        f"keeping {existing_chunk.chunk_id} "
                        f"(score {existing_chunk.similarity_percentage:.2f}%)"
                    )

        stats = {
            "exact_duplicates_removed": duplicates_removed,
        }

        if duplicates_removed > 0:
            logger.info(
                f"Exact deduplication: {original_count} → {len(deduplicated)} chunks "
                f"({duplicates_removed} exact duplicates removed)"
            )

        return deduplicated, stats


class SemanticDeduplicator:
    """Remove semantically similar chunks using embedding cosine similarity."""

    # Semantic similarity threshold: 0.92 = 92% similar
    # This catches paraphrased/near-duplicate content while keeping related but distinct chunks
    # 
    # Threshold guidelines:
    # - 0.95-0.99: Only removes almost identical content (very conservative)
    # - 0.90-0.95: Removes paraphrased content (recommended for deduplication)
    # - 0.80-0.90: Removes similar content (moderate - may remove useful variations)
    # - <0.80: Too aggressive - removes topically related but distinct content
    SIMILARITY_THRESHOLD = 0.90

    @staticmethod
    def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
        """
        Calculate cosine similarity between two embedding vectors.

        This is pure mathematical computation - no API calls needed!

        Formula: cos(θ) = (A · B) / (||A|| × ||B||)

        Args:
            vec1: First embedding vector
            vec2: Second embedding vector

        Returns:
            Similarity score between 0.0 and 1.0 (1.0 = identical)
        """
        try:
            vec1_np = np.array(vec1, dtype=np.float32)
            vec2_np = np.array(vec2, dtype=np.float32)

            dot_product = np.dot(vec1_np, vec2_np)
            norm1 = np.linalg.norm(vec1_np)
            norm2 = np.linalg.norm(vec2_np)

            if norm1 == 0 or norm2 == 0:
                return 0.0

            return float(dot_product / (norm1 * norm2))
        except Exception as e:
            logger.error(f"Error calculating cosine similarity: {e}")
            return 0.0

    @staticmethod
    def deduplicate(
        chunks: List[ChunkResult],
        embeddings: Optional[List[List[float]]] = None,
    ) -> Tuple[List[ChunkResult], Dict[str, Any]]:
        """
        Remove semantically similar chunks using embedding comparison.

        Strategy: Greedy clustering
        1. Sort chunks by relevance score (highest first)
        2. For each chunk, check if similar to any already-kept chunk
        3. If similar (≥95%), skip it; otherwise keep it

        Args:
            chunks: List of chunk results
            embeddings: Optional pre-computed embeddings from Milvus
                       If None, tries to extract from chunk.embedding attribute

        Returns:
            Tuple of (deduplicated_chunks, stats_dict)
        """
        if not chunks:
            return [], {
                "semantic_duplicates_removed": 0,
            }

        original_count = len(chunks)

        # Step 1: Get embeddings
        if embeddings is None:
            # Try to extract from chunks (Milvus should have returned them)
            embeddings = []
            for chunk in chunks:
                if hasattr(chunk, 'embedding') and chunk.embedding:
                    embeddings.append(chunk.embedding)
                else:
                    embeddings.append(None)
        
        # Debug: Check embedding quality
        non_none_embeddings = [emb for emb in embeddings if emb is not None]
        if non_none_embeddings:
            import numpy as np
            sample_emb = non_none_embeddings[0]
            logger.info(
                f"Embedding check: {len(non_none_embeddings)} embeddings available, "
                f"dimension={len(sample_emb)}, "
                f"sample_norm={np.linalg.norm(sample_emb):.3f}"
            )
            # Check if embeddings are all identical (which would explain high similarity)
            if len(non_none_embeddings) > 1:
                emb_arrays = [np.array(emb) for emb in non_none_embeddings[:5]]
                pairwise_sims = []
                for i in range(len(emb_arrays)):
                    for j in range(i+1, len(emb_arrays)):
                        sim = SemanticDeduplicator.cosine_similarity(
                            emb_arrays[i].tolist(), emb_arrays[j].tolist()
                        )
                        pairwise_sims.append(sim)
                if pairwise_sims:
                    logger.info(
                        f"Sample pairwise similarities (first 5 embeddings): "
                        f"min={np.min(pairwise_sims):.3f}, max={np.max(pairwise_sims):.3f}, "
                        f"mean={np.mean(pairwise_sims):.3f}"
                    )

        # Filter out chunks without embeddings
        valid_indices = [i for i, emb in enumerate(embeddings) if emb is not None]

        if len(valid_indices) < len(chunks):
            missing_count = len(chunks) - len(valid_indices)
            logger.warning(
                f"Only {len(valid_indices)}/{len(chunks)} chunks have embeddings. "
                f"Skipping semantic deduplication for {missing_count} chunks without embeddings."
            )

        if len(valid_indices) == 0:
            logger.error("No chunks have embeddings - cannot perform semantic deduplication")
            return chunks, {
                "semantic_duplicates_removed": 0,
                "similarity_threshold": SemanticDeduplicator.SIMILARITY_THRESHOLD,
                "error": "no_embeddings_available",
            }

        # Step 2: Sort by similarity score (keep highest-scored duplicates)
        sorted_indices = sorted(
            valid_indices,
            key=lambda i: chunks[i].similarity_percentage,
            reverse=True,
        )

        # Step 3: Greedy deduplication using cosine similarity
        kept_indices = set()
        duplicates_removed = 0
        
        # Debug: Track similarity scores
        similarity_scores = []

        for idx in sorted_indices:
            candidate_embedding = embeddings[idx]
            is_duplicate = False

            # Compare with all already-kept chunks (pure math - no API calls!)
            for kept_idx in kept_indices:
                similarity = SemanticDeduplicator.cosine_similarity(
                    candidate_embedding,
                    embeddings[kept_idx],
                )
                
                # Debug: Log all similarities
                similarity_scores.append(similarity)
                logger.debug(
                    f"Comparing chunk {chunks[idx].chunk_id} vs {chunks[kept_idx].chunk_id}: "
                    f"similarity={similarity:.3f}, threshold={SemanticDeduplicator.SIMILARITY_THRESHOLD:.3f}"
                )

                if similarity >= SemanticDeduplicator.SIMILARITY_THRESHOLD:
                    # Found semantic duplicate
                    is_duplicate = True
                    duplicates_removed += 1
                    logger.warning(
                        f"REMOVED semantic duplicate: {chunks[idx].chunk_id} "
                        f"(similarity {similarity:.3f} with {chunks[kept_idx].chunk_id}) "
                        f"[Threshold: {SemanticDeduplicator.SIMILARITY_THRESHOLD:.3f}]"
                    )
                    break

            if not is_duplicate:
                kept_indices.add(idx)
                logger.debug(f"KEPT chunk {chunks[idx].chunk_id} (no similar chunks found)")
        
        # Debug: Log similarity distribution
        if similarity_scores:
            import numpy as np
            logger.info(
                f"Similarity scores - Min: {np.min(similarity_scores):.3f}, "
                f"Max: {np.max(similarity_scores):.3f}, "
                f"Mean: {np.mean(similarity_scores):.3f}, "
                f"Median: {np.median(similarity_scores):.3f}"
            )

        # Step 4: Build deduplicated list (preserve original order)
        deduplicated = [chunks[i] for i in sorted(kept_indices)]

        # Add back chunks without embeddings (couldn't check for similarity)
        chunks_without_embeddings = [
            chunks[i] for i in range(len(chunks)) if i not in valid_indices
        ]
        if chunks_without_embeddings:
            deduplicated.extend(chunks_without_embeddings)
            logger.info(
                f"Added back {len(chunks_without_embeddings)} chunks without embeddings "
                "(could not check for semantic duplicates)"
            )

        stats = {
            "semantic_duplicates_removed": duplicates_removed,
            "similarity_threshold": SemanticDeduplicator.SIMILARITY_THRESHOLD,
        }

        if duplicates_removed > 0:
            logger.info(
                f"Semantic deduplication: {original_count} → {len(deduplicated)} chunks "
                f"({duplicates_removed} semantic duplicates removed at "
                f"{SemanticDeduplicator.SIMILARITY_THRESHOLD:.0%} threshold)"
            )

        return deduplicated, stats


class HybridDeduplicator:
    """
    Two-phase deduplication: exact then semantic.

    Phase 1: Fast exact text deduplication (removes 80-95% of duplicates in <1ms)
    Phase 2: Semantic deduplication on remaining chunks (catches paraphrases)

    This approach is optimal for production:
    - Fast (exact phase is O(n), semantic only on small remaining set)
    - Accurate (catches both exact and paraphrased duplicates)
    - Cost-effective (uses embeddings from Milvus - zero API calls)
    """

    def __init__(self, enable_semantic_dedup: bool = True):
        """
        Initialize hybrid deduplicator.
        
        Args:
            enable_semantic_dedup: If False, only runs exact text deduplication
                                  (useful if semantic dedup is too aggressive)
        """
        self.exact_deduplicator = ExactDeduplicator()
        self.semantic_deduplicator = SemanticDeduplicator()
        self.enable_semantic_dedup = enable_semantic_dedup

    def deduplicate(
        self,
        chunks: List[ChunkResult],
        embeddings: Optional[List[List[float]]] = None,
    ) -> Tuple[List[ChunkResult], Dict[str, Any]]:
        """
        Hybrid deduplication: exact then semantic.

        Args:
            chunks: List of chunk results
            embeddings: Optional pre-computed embeddings from Milvus

        Returns:
            Tuple of (deduplicated_chunks, combined_stats)
        """
        if not chunks:
            return [], {
                "exact_duplicates_removed": 0,
                "semantic_duplicates_removed": 0,
            }

        original_count = len(chunks)
        combined_stats = {}

        # Phase 1: Exact deduplication (always run - it's fast and free)
        logger.debug("Phase 1: Exact deduplication")
        chunks_after_exact, exact_stats = self.exact_deduplicator.deduplicate(chunks)
        combined_stats.update(exact_stats)

        # Phase 2: Semantic deduplication
        # Only run if enabled and we still have enough chunks to warrant it (>5 chunks)
        if self.enable_semantic_dedup and len(chunks_after_exact) > 5:
            logger.debug(
                f"Phase 2: Semantic deduplication on {len(chunks_after_exact)} remaining chunks"
            )

            # Build embeddings list for remaining chunks if not provided
            if embeddings is None:
                # Embeddings will be extracted from chunks in semantic deduplicator
                final_chunks, semantic_stats = self.semantic_deduplicator.deduplicate(
                    chunks_after_exact,
                    embeddings=None,
                )
            else:
                # Map embeddings to remaining chunks
                # Need to match original chunk indices to post-exact-dedup chunks
                chunk_id_to_embedding = {
                    id(chunks[i]): embeddings[i] for i in range(len(chunks))
                }
                remaining_embeddings = [
                    chunk_id_to_embedding.get(id(chunk)) for chunk in chunks_after_exact
                ]

                final_chunks, semantic_stats = self.semantic_deduplicator.deduplicate(
                    chunks_after_exact,
                    embeddings=remaining_embeddings,
                )

            combined_stats["semantic_duplicates_removed"] = semantic_stats.get(
                "semantic_duplicates_removed", 0
            )
            combined_stats["similarity_threshold"] = semantic_stats.get("similarity_threshold")
        else:
            if not self.enable_semantic_dedup:
                logger.info("Phase 2: Semantic deduplication disabled - skipping")
            else:
                logger.debug(
                    f"Phase 2: Skipped semantic deduplication (only {len(chunks_after_exact)} chunks remaining)"
                )
            final_chunks = chunks_after_exact
            combined_stats["semantic_duplicates_removed"] = 0
            combined_stats["similarity_threshold"] = SemanticDeduplicator.SIMILARITY_THRESHOLD

        total_removed = (
            combined_stats.get("exact_duplicates_removed", 0)
            + combined_stats.get("semantic_duplicates_removed", 0)
        )

        if total_removed > 0:
            logger.info(
                f"Hybrid deduplication complete: {original_count} → {len(final_chunks)} chunks "
                f"(removed {total_removed} total: "
                f"{combined_stats['exact_duplicates_removed']} exact + "
                f"{combined_stats['semantic_duplicates_removed']} semantic)"
            )

        return final_chunks, combined_stats


def _build_mmr_matrices(
    chunks_with_embeddings: List[Tuple[int, ChunkResult]],
    query_embedding: Optional[List[float]],
    retrieval_method: str,
) -> Tuple[np.ndarray, np.ndarray]:
    """Build the normalised embedding matrix and relevance score vector.

    For semantic retrieval, relevance is the stored cosine_similarity
    (true cosine similarity from Milvus inner-product search).  For
    hybrid retrieval the stored score is a fused RRF value that mixes
    dense and sparse signals — not a geometric quantity comparable to
    embedding-space cosine similarity.  In that case relevance is
    recomputed as the dot product of the normalised query and
    candidate vectors.

    Returns:
        (candidate_vecs, relevance_scores) — both as numpy arrays,
        candidate_vecs are L2-normalised so dot product == cosine similarity.
    """
    candidate_vecs = np.array(
        [chunk.embedding for _, chunk in chunks_with_embeddings], dtype=np.float32
    )
    norms = np.linalg.norm(candidate_vecs, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    candidate_vecs = candidate_vecs / norms

    is_hybrid = retrieval_method.lower() not in {"semantic", "dense"}
    if is_hybrid:
        if query_embedding is None:
            raise ValueError(
                "query_embedding is required for hybrid retrieval so that "
                "MMR relevance can be computed in embedding space."
            )
        query_vec = np.array(query_embedding, dtype=np.float32)
        query_norm = np.linalg.norm(query_vec)
        if query_norm > 0:
            query_vec = query_vec / query_norm
        relevance_scores = candidate_vecs @ query_vec
    else:
        relevance_scores = np.array(
            [chunk.cosine_similarity for _, chunk in chunks_with_embeddings],
            dtype=np.float32,
        )

    return candidate_vecs, relevance_scores


def _mmr_iterative_select(
    candidate_vecs: np.ndarray,
    relevance_scores: np.ndarray,
    k: int,
    lambda_param: float,
) -> List[int]:
    """Run the iterative MMR selection loop.

    Each iteration picks the candidate that maximises
    ``lambda * relevance - (1 - lambda) * max_similarity_to_selected``.

    Args:
        candidate_vecs: (n, dim) L2-normalised embedding matrix.
        relevance_scores: (n,) relevance score per candidate.
        k: Number of items to select.
        lambda_param: Relevance vs diversity balance.

    Returns:
        List of selected indices into the candidate arrays.
    """
    n = len(relevance_scores)
    slots = min(k, n)

    selected_indices: List[int] = []
    remaining = set(range(n))
    max_sim_to_selected = np.full(n, -np.inf, dtype=np.float32)

    for _ in range(slots):
        if not remaining:
            break

        remaining_list = list(remaining)

        if not selected_indices:
            best = max(remaining_list, key=lambda i: relevance_scores[i])
        else:
            last_selected_vec = candidate_vecs[selected_indices[-1]]
            sims_to_last = candidate_vecs @ last_selected_vec
            max_sim_to_selected = np.maximum(max_sim_to_selected, sims_to_last)

            best = -1
            best_mmr = -float("inf")
            for i in remaining_list:
                redundancy = max_sim_to_selected[i] if max_sim_to_selected[i] != -np.inf else 0.0
                mmr = lambda_param * relevance_scores[i] - (1 - lambda_param) * redundancy
                if mmr > best_mmr:
                    best_mmr = mmr
                    best = i

        selected_indices.append(best)
        remaining.discard(best)

    return selected_indices


def mmr_select(
    chunks: List[ChunkResult],
    k: int,
    query_embedding: Optional[List[float]] = None,
    retrieval_method: str = "semantic",
    lambda_param: float = MMR_LAMBDA_DEFAULT,
) -> Tuple[List[ChunkResult], Dict[str, Any]]:
    """Select top-k chunks using Maximal Marginal Relevance.

    MMR balances relevance to the query against redundancy with
    already-selected chunks.  For each iteration it picks the chunk
    that maximises:

        MMR = lambda * relevance - (1 - lambda) * max_similarity_to_selected

    This produces a result set that is both relevant and diverse —
    unlike threshold-based dedup which makes a binary keep/drop
    decision with no awareness of the query or of how many items
    have already been selected.

    See ``_build_mmr_matrices`` for how relevance is scored
    differently for semantic vs hybrid retrieval.

    Args:
        chunks: Chunks to select from (should already be exact-deduped).
        k: Number of chunks to select.
        query_embedding: The query vector.  Required when
            ``retrieval_method`` is ``"hybrid"`` so that relevance
            can be recomputed in embedding space.  Ignored for
            semantic retrieval.
        retrieval_method: ``"semantic"`` or ``"hybrid"``.  Controls
            whether stored scores are trusted or recomputed.
        lambda_param: Balance between relevance (1.0) and diversity
            (0.0).  Defaults to 0.8 (conservative — favours relevance).
            Clamped to [0, 1].

    Returns:
        Tuple of (selected_chunks, stats_dict).
    """
    lambda_param = max(0.0, min(1.0, lambda_param))

    if not chunks or k <= 0:
        return [], {"mmr_selected": 0, "mmr_lambda": lambda_param, "mmr_no_embedding_count": 0}

    # Partition chunks: those with embeddings participate in MMR,
    # those without are appended afterward in original rank order.
    with_emb: List[Tuple[int, ChunkResult]] = []
    without_emb: List[ChunkResult] = []
    for idx, chunk in enumerate(chunks):
        if chunk.embedding is not None and len(chunk.embedding) > 0:
            with_emb.append((idx, chunk))
        else:
            without_emb.append(chunk)

    if without_emb:
        logger.warning(
            "MMR: %d/%d chunks have no embedding — appended after selection in original rank order",
            len(without_emb), len(chunks),
        )

    if not with_emb:
        return chunks[:k], {
            "mmr_selected": min(k, len(chunks)),
            "mmr_lambda": lambda_param,
            "mmr_no_embedding_count": len(without_emb),
        }

    # Score and select
    candidate_vecs, relevance_scores = _build_mmr_matrices(
        with_emb, query_embedding, retrieval_method,
    )
    selected_indices = _mmr_iterative_select(
        candidate_vecs, relevance_scores, k, lambda_param,
    )

    # Assemble: MMR-selected chunks first, then chunks without
    # embeddings up to the remaining budget.
    selected_chunks = [with_emb[i][1] for i in selected_indices]
    remaining_budget = k - len(selected_chunks)
    if remaining_budget > 0 and without_emb:
        selected_chunks.extend(without_emb[:remaining_budget])

    stats = {
        "mmr_selected": len(selected_chunks),
        "mmr_lambda": lambda_param,
        "mmr_no_embedding_count": len(without_emb),
    }
    logger.info(
        "MMR selection: %d candidates → %d selected (lambda=%.2f, %d without embeddings)",
        len(chunks), len(selected_chunks), lambda_param, len(without_emb),
    )

    return selected_chunks, stats
