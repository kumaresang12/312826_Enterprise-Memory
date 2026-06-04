from __future__ import annotations

import logging
import numpy as np
from typing import Any, Dict, List


logger = logging.getLogger(__name__)


class MMRApplyertoPool:
    def __init__(self, lambda_param: float = 0.65):
        self.lambda_param = lambda_param

    def apply_mmr(self, candidate_pool: List[Dict[str, Any]], query_embedding, top_k: int = 10):
        if not candidate_pool or top_k <= 0:
            return []

        try:
            query_vector = np.asarray(query_embedding, dtype=np.float32).reshape(-1)
        except (TypeError, ValueError):
            logger.warning("MMR skipped: invalid query embedding type")
            return []

        if query_vector.size == 0:
            logger.warning("MMR skipped: empty query embedding")
            return []

        valid_candidates: list[Dict[str, Any]] = []
        candidate_vectors: list[np.ndarray] = []
        for item in candidate_pool:
            raw_embedding = item.get("embedding")
            if raw_embedding is None:
                continue
            try:
                emb = np.asarray(raw_embedding, dtype=np.float32).reshape(-1)
            except (TypeError, ValueError):
                continue
            if emb.size != query_vector.size:
                continue
            valid_candidates.append(item)
            candidate_vectors.append(emb)

        if not valid_candidates:
            logger.info("MMR candidate pool has no valid embeddings; returning empty result")
            return []

        candidate_embeddings = np.vstack(candidate_vectors)
        relevance_scores = candidate_embeddings @ query_vector

        selected: list[int] = []
        selected_score: list[float] = []
        remaining = list(range(len(valid_candidates)))
        
        while remaining and len(selected) < top_k:
            if not selected:
                best = max(remaining, key=lambda id: relevance_scores[id])
                best_score = relevance_scores[best]
            else:
                selected_mat = candidate_embeddings[selected]
                best, best_score = None, -1e9
                for i in remaining:
                    div = float(np.max(candidate_embeddings[i] @ selected_mat.T))
                    s = self.lambda_param * float(relevance_scores[i]) - (1 - self.lambda_param) * div
                    if s > best_score:
                        best, best_score = i, s
            selected.append(best)
            selected_score.append(best_score)
            remaining.remove(best)

        for i in range(len(selected)):
            valid_candidates[selected[i]]["mmr_score"] = selected_score[i]

        return [valid_candidates[i] for i in selected]

