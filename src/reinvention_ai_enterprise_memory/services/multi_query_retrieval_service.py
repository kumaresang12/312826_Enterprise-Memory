"""
Multi-Query Retrieval Service
Implements multi-query retrieval with RRF (Reciprocal Rank Fusion) scoring
"""

import json
import logging
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional

from src.reinvention_ai_enterprise_memory.core.adapters.milvus_adapter import MilvusAdapter
from src.reinvention_ai_enterprise_memory.core.processors import LiteLLMEmbeddingService

logger = logging.getLogger(__name__)


class MultiQueryRetrievalService:
    """Service for multi-query retrieval with RRF fusion"""

    # Hardcoded constants as per requirements
    NUM_QUERY_VARIATIONS = 5
    RRF_K = 60
    PER_QUERY_K_MULTIPLIER = 2  # Fetch 2x candidates per query for better RRF fusion

    @staticmethod
    def _parse_query_variations(llm_response: str) -> List[str]:
        """
        Parse LLM response to extract query variations
        
        Handles multiple formats:
        - JSON array: ["query1", "query2", ...]
        - Numbered list: 1. query1\n2. query2\n...
        - Bullet list: - query1\n- query2\n...
        
        Args:
            llm_response: Raw LLM response text
            
        Returns:
            List of query variations (up to NUM_QUERY_VARIATIONS)
        """
        queries = []
        
        # Try JSON format first
        try:
            # Look for JSON array in the response
            json_match = re.search(r'\[.*\]', llm_response, re.DOTALL)
            if json_match:
                parsed = json.loads(json_match.group(0))
                if isinstance(parsed, list):
                    queries = [str(q).strip() for q in parsed if q]
                    if queries:
                        logger.info(f"Parsed {len(queries)} queries from JSON format")
                        return queries[:MultiQueryRetrievalService.NUM_QUERY_VARIATIONS]
        except (json.JSONDecodeError, Exception) as e:
            logger.debug(f"Failed to parse JSON format: {e}")
        
        # Try numbered list (1. query, 2. query, etc.)
        numbered_pattern = re.compile(r'^\s*\d+[\.)]\s*(.+?)$', re.MULTILINE)
        numbered_matches = numbered_pattern.findall(llm_response)
        if numbered_matches:
            queries = [q.strip() for q in numbered_matches if q.strip()]
            if queries:
                logger.info(f"Parsed {len(queries)} queries from numbered list format")
                return queries[:MultiQueryRetrievalService.NUM_QUERY_VARIATIONS]
        
        # Try bullet list (- query or * query)
        bullet_pattern = re.compile(r'^\s*[-*]\s*(.+?)$', re.MULTILINE)
        bullet_matches = bullet_pattern.findall(llm_response)
        if bullet_matches:
            queries = [q.strip() for q in bullet_matches if q.strip()]
            if queries:
                logger.info(f"Parsed {len(queries)} queries from bullet list format")
                return queries[:MultiQueryRetrievalService.NUM_QUERY_VARIATIONS]
        
        # Fallback: split by newlines and filter
        lines = llm_response.strip().split('\n')
        queries = [
            line.strip() 
            for line in lines 
            if line.strip() and len(line.strip()) > 10  # Minimum query length
        ]
        
        if queries:
            logger.info(f"Parsed {len(queries)} queries from line-by-line format")
            return queries[:MultiQueryRetrievalService.NUM_QUERY_VARIATIONS]
        
        logger.warning("Failed to parse any query variations from LLM response")
        return []

    @staticmethod
    def generate_query_variations(
        original_query: str,
        llm_service: LiteLLMEmbeddingService,
        llm_model: str
    ) -> List[str]:
        """
        Generate multiple query variations with same intent using LLM
        
        Args:
            original_query: Original user query
            llm_service: LiteLLM embedding service for LLM calls
            llm_model: Model name to use for generation
            
        Returns:
            List of query variations (including original query as first item)
        """
        prompt = f"""You are a search query reformulation expert. Your task is to generate {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS} different variations of the given search query that maintain the SAME INTENT but use different wording, phrasing, or perspectives.

                    Original Query: "{original_query}"

                    Requirements:
                    1. All variations must seek the SAME INFORMATION as the original query
                    2. Use different vocabulary, sentence structures, or perspectives
                    3. Keep variations concise and clear (similar length to original)
                    4. Do NOT change the underlying intent or meaning
                    5. Generate EXACTLY {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS} variations

                    Return ONLY a JSON array of {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS} query strings, nothing else.

                    Example format:
                    ["variation 1", "variation 2", "variation 3", "variation 4", "variation 5"]

                    Generate {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS} variations now:"""

        try:
            logger.info(f"Generating {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS} query variations for: '{original_query}'")
            
            llm_response = llm_service.generate_llm_response(
                prompt=prompt,
                model=llm_model,
                temperature=0.7,
                max_tokens=512
            )
            
            # Parse the variations from LLM response
            variations = MultiQueryRetrievalService._parse_query_variations(llm_response)
            
            # Ensure we have at least some variations
            if not variations:
                logger.warning("LLM did not generate valid query variations, using original query only")
                return [original_query]
            
            # If we got fewer than requested, log it but continue
            if len(variations) < MultiQueryRetrievalService.NUM_QUERY_VARIATIONS:
                logger.warning(
                    f"LLM generated only {len(variations)} variations "
                    f"(expected {MultiQueryRetrievalService.NUM_QUERY_VARIATIONS})"
                )
            
            logger.info(f"Successfully generated {len(variations)} query variations")
            logger.debug(f"Query variations: {variations}")
            
            return variations
            
        except Exception as e:
            logger.error(f"Failed to generate query variations: {e}", exc_info=True)
            # Fallback to original query only
            return [original_query]

    @staticmethod
    def execute_parallel_searches(
        queries: List[str],
        embedding_service: LiteLLMEmbeddingService,
        milvus_adapter: MilvusAdapter,
        collection_name: str,
        tenant_id: str,
        top_k: int,
        similarity_threshold: float,
        specified_version: Optional[int] = None,
        ingestion_ids: Optional[List[str] | str] = None
    ) -> Dict[int, List[Dict[str, Any]]]:
        """
        Execute searches for all query variations and collect results
        
        Args:
            queries: List of query variations
            embedding_service: Service for generating embeddings
            milvus_adapter: Milvus adapter for vector search
            collection_name: Milvus collection name
            tenant_id: Tenant identifier
            top_k: Number of results per query
            similarity_threshold: Minimum similarity threshold
            specified_version: Optional version filter
            ingestion_ids: Optional ingestion ID filter
            
        Returns:
            Dictionary mapping query index to list of results
        """
        query_results = {}
        
        try:
            # Generate embeddings for all queries
            logger.info(f"Generating embeddings for {len(queries)} query variations")
            query_embeddings = embedding_service.generate_embeddings(queries)
            
            if len(query_embeddings) != len(queries):
                logger.error(
                    f"Embedding count mismatch: {len(query_embeddings)} embeddings "
                    f"for {len(queries)} queries"
                )
                return query_results
            
            # Execute search for each query
            for idx, (query, embedding) in enumerate(zip(queries, query_embeddings)):
                logger.info(f"Executing search {idx + 1}/{len(queries)}: '{query[:50]}...'")
                
                try:
                    results = milvus_adapter.search_similar_semantic(
                        collection_name=collection_name,
                        query_embedding=embedding,
                        tenant_id=tenant_id,
                        top_k=top_k,
                        specified_version=specified_version,
                        ingestion_ids=ingestion_ids
                    )
                    
                    # Filter by similarity threshold
                    filtered_results = [
                        r for r in results
                        if float(r.get("score", 0.0) or 0.0) >= similarity_threshold
                    ]
                    
                    query_results[idx] = filtered_results
                    logger.info(
                        f"Query {idx + 1} returned {len(filtered_results)} results "
                        f"(after threshold filtering from {len(results)})"
                    )
                    
                except Exception as e:
                    logger.error(f"Failed to search for query {idx + 1}: {e}", exc_info=True)
                    query_results[idx] = []
            
            return query_results
            
        except Exception as e:
            logger.error(f"Failed to execute parallel searches: {e}", exc_info=True)
            return query_results

    @staticmethod
    def apply_rrf_fusion(
        query_results: Dict[int, List[Dict[str, Any]]],
        k: int = RRF_K
    ) -> List[Dict[str, Any]]:
        """
        Apply Reciprocal Rank Fusion (RRF) to merge results from multiple queries
        
        RRF Formula: score(chunk) = Σ (1 / (k + rank_in_query_i))
        where k is a constant (default 60) and rank starts at 1
        
        Args:
            query_results: Dictionary mapping query index to ranked results
            k: RRF constant (default 60)
            
        Returns:
            List of chunks sorted by RRF score (descending)
        """
        logger.info(f"Applying RRF fusion with k={k} across {len(query_results)} query result sets")
        
        # Track RRF scores for each unique chunk
        chunk_scores = defaultdict(float)
        chunk_data = {}  # Store full chunk data by unique_id
        
        # Debug: Log query result structure
        for query_idx, results in query_results.items():
            logger.info(f"Query {query_idx}: {len(results)} results")
            if results:
                sample_keys = list(results[0].keys()) if results else []
                logger.debug(f"Query {query_idx} sample chunk keys: {sample_keys}")
        
        # Calculate RRF score for each chunk across all queries
        for query_idx, results in query_results.items():
            for rank, chunk in enumerate(results, start=1):
                # Use multiple fallback options for unique ID
                # Priority: chunk_id > id > (ingestion_id + text hash)
                chunk_id = chunk.get("chunk_id")
                milvus_id = chunk.get("id")
                
                # Create a unique identifier
                if chunk_id:
                    unique_id = f"chunk:{chunk_id}"
                elif milvus_id:
                    unique_id = f"id:{milvus_id}"
                else:
                    # Last resort: use ingestion_id + text hash
                    ingestion_id = chunk.get("ingestion_id", "unknown")
                    text_hash = hash(chunk.get("text", "")[:100])
                    unique_id = f"hash:{ingestion_id}:{text_hash}"
                    logger.warning(
                        f"Chunk in query {query_idx} missing both chunk_id and id, "
                        f"using hash-based ID: {unique_id}"
                    )
                
                # Calculate RRF contribution from this query
                rrf_contribution = 1.0 / (k + rank)
                chunk_scores[unique_id] += rrf_contribution
                
                # Store chunk data (only once per unique chunk)
                if unique_id not in chunk_data:
                    chunk_data[unique_id] = chunk
                
                logger.debug(
                    f"Chunk {unique_id} from query {query_idx}: "
                    f"rank={rank}, rrf_contribution={rrf_contribution:.6f}"
                )
        
        # Build final result list with RRF scores
        fused_results = []
        for chunk_id, rrf_score in chunk_scores.items():
            chunk = chunk_data[chunk_id].copy()
            chunk["rrf_score"] = rrf_score
            # Keep original cosine similarity for reference
            chunk["original_score"] = chunk.get("score", 0.0)
            fused_results.append(chunk)
        
        # Sort by RRF score (descending)
        fused_results.sort(key=lambda x: x["rrf_score"], reverse=True)
        
        logger.info(
            f"RRF fusion complete: {len(fused_results)} unique chunks "
            f"(from {sum(len(r) for r in query_results.values())} total results)"
        )
        
        if fused_results:
            top_score = fused_results[0]["rrf_score"]
            bottom_score = fused_results[-1]["rrf_score"]
            logger.info(f"RRF score range: {bottom_score:.6f} to {top_score:.6f}")
        
        return fused_results

    def execute_multi_query_retrieval(
        self,
        original_query: str,
        embedding_service: LiteLLMEmbeddingService,
        milvus_adapter: MilvusAdapter,
        llm_model: str,
        collection_name: str,
        tenant_id: str,
        candidate_k: int,
        similarity_threshold: float,
        specified_version: Optional[int] = None,
        ingestion_ids: Optional[List[str] | str] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute complete multi-query retrieval pipeline
        
        Steps:
        1. Generate N query variations with same intent
        2. For each variation: embed + search Milvus
        3. Apply RRF fusion to merge and rank results
        4. Return top-K fused results
        
        Args:
            original_query: Original user query
            embedding_service: LiteLLM service for embeddings and LLM calls
            milvus_adapter: Milvus adapter for vector search
            llm_model: Model name for query generation
            collection_name: Milvus collection name
            tenant_id: Tenant identifier
            candidate_k: Number of candidates to retrieve
            similarity_threshold: Minimum similarity threshold
            specified_version: Optional version filter
            ingestion_ids: Optional ingestion ID filter
            
        Returns:
            List of chunks with RRF scores, sorted by relevance
        """
        try:
            logger.info(
                f"Starting multi-query retrieval pipeline for query: '{original_query[:100]}...'"
            )
            
            # Step 1: Generate query variations
            query_variations = self.generate_query_variations(
                original_query=original_query,
                llm_service=embedding_service,
                llm_model=llm_model
            )
            
            if not query_variations:
                logger.error("No query variations generated, cannot proceed with multi-query retrieval")
                return []
            
            # Include original query as first query (standard multi-query approach)
            # This ensures we don't lose results that match the exact user phrasing
            all_queries = [original_query] + query_variations
            logger.info(
                f"Multi-query expansion: 1 original + {len(query_variations)} variations = "
                f"{len(all_queries)} total queries"
            )
            
            # Calculate per-query candidates with multiplier for better RRF fusion
            # Fetching more candidates per query improves final ranking quality
            per_query_k = max(candidate_k * self.PER_QUERY_K_MULTIPLIER, 12)
            logger.info(
                f"Using per-query top_k={per_query_k} "
                f"(candidate_k={candidate_k} × {self.PER_QUERY_K_MULTIPLIER})"
            )
            
            # Step 2: Execute searches for all queries (original + variations)
            query_results = self.execute_parallel_searches(
                queries=all_queries,
                embedding_service=embedding_service,
                milvus_adapter=milvus_adapter,
                collection_name=collection_name,
                tenant_id=tenant_id,
                top_k=per_query_k,
                similarity_threshold=similarity_threshold,
                specified_version=specified_version,
                ingestion_ids=ingestion_ids
            )
            
            if not query_results:
                logger.warning("No results from any query variation")
                return []
            
            # Step 3: Apply RRF fusion
            fused_results = self.apply_rrf_fusion(
                query_results=query_results,
                k=self.RRF_K
            )
            
            logger.info(
                f"Multi-query retrieval complete: {len(fused_results)} unique chunks retrieved"
            )
            
            return fused_results
            
        except Exception as e:
            logger.error(f"Multi-query retrieval failed: {e}", exc_info=True)
            return []
