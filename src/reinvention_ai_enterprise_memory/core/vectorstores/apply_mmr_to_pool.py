from __future__ import annotations

import numpy as np
from typing import Any, Dict, List


class MMRApplyertoPool:
    def __init__(self, lambda_param: float = 0.65):
        self.lambda_param = lambda_param

    def apply_mmr(self, candidate_pool: List[Dict[str, Any]], query_embedding, top_k: int = 10):
        if not candidate_pool:
            return []
        valid_candidates = [
            item for item in candidate_pool
            if item.get("embedding") is not None
        ]

        if not valid_candidates:
            return []

        candidate_embeddings = np.array([item["embedding"] for item in valid_candidates])
        relevance_scores = np.dot(candidate_embeddings, query_embedding)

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

