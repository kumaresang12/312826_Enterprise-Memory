"""
Topic Modeler Factory
Factory pattern for creating topic modeler instances based on strategy
"""

import logging
from typing import Dict, Type

from src.reinvention_ai_enterprise_memory.core.topic_modelers.base_topic_modeler import BaseTopicModeler
from src.reinvention_ai_enterprise_memory.core.topic_modelers.bertopic_modeler import BERTopicModeler
from src.reinvention_ai_enterprise_memory.core.topic_modelers.lda_modeler import LDATopicModeler
from src.reinvention_ai_enterprise_memory.core.topic_modelers.kmeans_modeler import KMeansTopicModeler
from src.reinvention_ai_enterprise_memory.core.topic_modelers.no_topic_modeler import NoTopicModeler

logger = logging.getLogger(__name__)


class TopicModelerFactory:
    """Factory to create appropriate topic modeler based on strategy"""
    
    _modelers: Dict[str, Type[BaseTopicModeler]] = {
        'bertopic': BERTopicModeler,
        'lda': LDATopicModeler,
        'kmeans': KMeansTopicModeler,
        'none': NoTopicModeler,
    }
    
    @staticmethod
    def create_modeler(strategy: str, **kwargs) -> BaseTopicModeler:
        """
        Create topic modeler instance based on strategy
        
        Args:
            strategy: Topic modeling strategy name
            **kwargs: Additional parameters for the modeler
            
        Returns:
            BaseTopicModeler instance
            
        Raises:
            ValueError: If strategy is not supported
        """
        strategy_lower = strategy.lower()
        
        if strategy_lower not in TopicModelerFactory._modelers:
            logger.error(f"Unsupported topic modeling strategy: {strategy}")
            raise ValueError(
                f"Unsupported topic modeling strategy: {strategy}. "
                f"Available: {', '.join(TopicModelerFactory._modelers.keys())}"
            )
        
        modeler_class = TopicModelerFactory._modelers[strategy_lower]
        logger.info(f"Creating topic modeler: {modeler_class.__name__}")
        return modeler_class(**kwargs)
    
    @staticmethod
    def register_modeler(strategy: str, modeler_class: Type[BaseTopicModeler]):
        """
        Register a new topic modeler strategy
        
        Args:
            strategy: Strategy name
            modeler_class: Modeler class to register
        """
        TopicModelerFactory._modelers[strategy.lower()] = modeler_class
        logger.info(f"Registered new topic modeler strategy: {strategy}")
    
    @staticmethod
    def get_available_strategies() -> list:
        """Get list of available topic modeling strategies"""
        return list(TopicModelerFactory._modelers.keys())
