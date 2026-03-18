"""
Test: Cache Invalidation
Validates that cache entries are correctly invalidated when memories update.
"""
import sys
import os
import time
import pytest
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from redis_embedding_cache import (
    get_or_create_embedding,
    get_embedding_from_cache,
    invalidate_cache_entry,
    invalidate_all_cache,
    store_embedding_in_cache,
    generate_embedding,
    get_cache_entry,
    CACHE_TTL_SECONDS
)


class TestCacheInvalidation:
    """Test suite for cache invalidation correctness"""

    @pytest.fixture(autouse=True)
    def setup_teardown(self):
        """Clear cache before and after each test"""
        invalidate_all_cache()
        yield
        invalidate_all_cache()

    def test_invalidate_single_entry(self):
        """
        Acceptance: Invalidation works on memory update
        Validates that a single cache entry can be invalidated
        """
        query = "What is machine learning?"
        
        # Cache the query
        embedding1 = get_or_create_embedding(query)
        assert get_embedding_from_cache(query) is not None, "Entry should be cached"
        
        # Invalidate the entry
        result = invalidate_cache_entry(query)
        assert result is True, "Invalidation should return True"
        
        # Verify it's no longer in cache
        assert get_embedding_from_cache(query) is None, "Entry should be removed from cache"
        
        print("\n✅ Single entry invalidation successful")

    def test_invalidate_does_not_affect_other_entries(self):
        """
        Validates that invalidating one entry doesn't affect others
        """
        queries = [
            "Machine learning basics",
            "Deep learning overview",
            "Natural language processing",
            "Computer vision"
        ]
        
        # Cache all queries
        for query in queries:
            get_or_create_embedding(query)
        
        # Verify all are cached
        for query in queries:
            assert get_embedding_from_cache(query) is not None, f"{query} should be cached"
        
        # Invalidate second query
        invalidate_cache_entry(queries[1])
        
        # Verify only second is invalidated
        assert get_embedding_from_cache(queries[0]) is not None, "First should still be cached"
        assert get_embedding_from_cache(queries[1]) is None, "Second should be invalidated"
        assert get_embedding_from_cache(queries[2]) is not None, "Third should still be cached"
        assert get_embedding_from_cache(queries[3]) is not None, "Fourth should still be cached"
        
        print("\n✅ Selective invalidation works correctly")

    def test_invalidate_all_entries(self):
        """
        Validates that invalidate_all_cache clears all entries
        """
        queries = ["Query " + str(i) for i in range(10)]
        
        # Cache all queries
        for query in queries:
            get_or_create_embedding(query)
        
        # Verify all are cached
        for query in queries:
            assert get_embedding_from_cache(query) is not None, f"{query} should be cached"
        
        # Invalidate all
        invalidate_all_cache()
        
        # Verify all are gone
        for query in queries:
            assert get_embedding_from_cache(query) is None, f"{query} should be cleared"
        
        print("\n✅ Full cache invalidation works correctly")

    def test_cache_entry_update_after_invalidation(self):
        """
        Validates that re-caching after invalidation works correctly
        """
        query = "Tell me about transformers"
        
        # Cache initial embedding
        embedding1 = get_or_create_embedding(query)
        cached1 = get_cache_entry(query)
        assert cached1 is not None, "Entry should be cached"
        timestamp1 = cached1['created_at']
        
        # Small delay to ensure time difference
        time.sleep(0.1)
        
        # Invalidate and re-cache
        invalidate_cache_entry(query)
        assert get_embedding_from_cache(query) is None, "Entry should be invalidated"
        
        time.sleep(0.1)
        
        embedding2 = get_or_create_embedding(query)
        cached2 = get_cache_entry(query)
        assert cached2 is not None, "Entry should be re-cached"
        timestamp2 = cached2['created_at']
        
        # Timestamps should be different (second should be later)
        assert timestamp2 >= timestamp1, "Re-cached entry should have newer timestamp"
        
        print("\n✅ Cache re-entry after invalidation works correctly")

    def test_multiple_queries_selective_invalidation(self):
        """
        Validates workflow: cache multiple, invalidate some, verify consistency
        """
        query_a = "What is artificial intelligence?"
        query_b = "What is machine learning?"
        query_c = "What is deep learning?"
        
        # Cache all three
        get_or_create_embedding(query_a)
        get_or_create_embedding(query_b)
        get_or_create_embedding(query_c)
        
        # Simulate memory update: invalidate B
        invalidate_cache_entry(query_b)
        
        # Verify state
        assert get_embedding_from_cache(query_a) is not None, "A should be cached"
        assert get_embedding_from_cache(query_b) is None, "B should be invalidated"
        assert get_embedding_from_cache(query_c) is not None, "C should be cached"
        
        # Request B again (should be re-computed)
        embedding_b = get_or_create_embedding(query_b)
        assert get_embedding_from_cache(query_b) is not None, "B should be re-cached"
        
        print("\n✅ Selective invalidation with re-caching works")

    def test_invalidation_metadata_consistency(self):
        """
        Validates that cache entry metadata is consistent before and after operations
        """
        query = "How do neural networks learn?"
        
        # Cache entry
        get_or_create_embedding(query)
        entry1 = get_cache_entry(query)
        
        assert entry1['text'] == query, "Text should match"
        assert len(entry1['embedding']) == 384, "Embedding dimension should be 384"
        assert entry1['model'] == "sentence-transformers/all-MiniLM-L6-v2", "Model name should match"
        assert 'created_at' in entry1, "Should have creation timestamp"
        
        # Invalidate and re-cache
        invalidate_cache_entry(query)
        
        # Re-cache
        get_or_create_embedding(query)
        entry2 = get_cache_entry(query)
        
        assert entry2['text'] == query, "Text should still match"
        assert len(entry2['embedding']) == 384, "Embedding dimension should still be 384"
        assert entry2['model'] == "sentence-transformers/all-MiniLM-L6-v2", "Model name should still match"
        
        print("\n✅ Metadata consistency maintained through invalidation cycle")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
