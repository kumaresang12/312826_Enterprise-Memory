"""
No Topic Modeler
Skips topic modeling - treats each document/chunk as its own topic
"""

from typing import List, Any
import logging

from src.reinvention_ai_enterprise_memory.core.topic_modelers.base_topic_modeler import BaseTopicModeler

logger = logging.getLogger(__name__)


class NoTopicModeler(BaseTopicModeler):
    """No-op topic modeler that treats each chunk as separate topic"""
    
    def fit(self, embeddings: List[List[float]], docs: List[str]) -> Any:
        """
        Skip topic modeling - return docs as-is
        
        Args:
            embeddings: List of embedding vectors
            docs: List of document texts
            
        Returns:
            Simple model dict with docs
        """
        logger.info("No topic modeling - treating each chunk as separate topic")
        
        return {
            'docs': docs,
            'embeddings': embeddings,
            'topics': list(range(len(docs)))  # Each doc is its own topic
        }
    
    def get_topics(self, model: Any) -> Any:
        """
        Get topics (one per document)
        
        Args:
            model: Model dict
            
        Returns:
            Topic information
        """
        docs = model['docs']
        
        topics = []
        for i, doc in enumerate(docs):
            topics.append({
                'topic_id': i,
                'name': f"Topic_{i}",
                'doc_count': 1
            })
        
        return topics
