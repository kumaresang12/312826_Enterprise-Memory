"""
Base Topic Modeler Interface
Abstract base class for all topic modeling strategies
"""

from abc import ABC, abstractmethod
from typing import List, Any


class BaseTopicModeler(ABC):
    """Abstract base class for topic modelers"""
    
    @abstractmethod
    def fit(self, embeddings: List[List[float]], docs: List[str]) -> Any:
        """
        Fit topic model on documents and embeddings
        
        Args:
            embeddings: List of embedding vectors
            docs: List of document texts
            
        Returns:
            Fitted topic model
        """
        pass
    
    @abstractmethod
    def get_topics(self, model: Any) -> Any:
        """
        Get topics from fitted model
        
        Args:
            model: Fitted topic model
            
        Returns:
            Topic information
        """
        pass
