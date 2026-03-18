"""
Vector Store Factory
Factory pattern for creating vector store adapter instances based on strategy
"""

import logging
from typing import Dict, Type

from src.reinvention_ai_enterprise_memory.core.vectorstores.base_vector_store import VectorStoreAdapter
from src.reinvention_ai_enterprise_memory.core.vectorstores.milvus_vector_adapter import MilvusVectorAdapter
from src.reinvention_ai_enterprise_memory.core.vectorstores.postgres_vector_adapter import PostgresVectorAdapter
from src.reinvention_ai_enterprise_memory.core.vectorstores.aws_managed_postgres_vector_adapter import AWSManagedPostgresVectorAdapter

logger = logging.getLogger(__name__)


class VectorStoreFactory:
    """Factory to create appropriate vector store adapter based on strategy"""
    
    _adapters: Dict[str, Type[VectorStoreAdapter]] = {
        'milvus': MilvusVectorAdapter,
        'postgres': PostgresVectorAdapter,
        'aws_managed_postgres': AWSManagedPostgresVectorAdapter,
        'rds': AWSManagedPostgresVectorAdapter,  # Alias for backward compatibility
    }
    
    @staticmethod
    def create_adapter(strategy: str, **kwargs) -> VectorStoreAdapter:
        """
        Create vector store adapter instance based on strategy
        
        Args:
            strategy: Vector store strategy name
            **kwargs: Additional parameters for the adapter
            
        Returns:
            VectorStoreAdapter instance
            
        Raises:
            ValueError: If strategy is not supported
        """
        strategy_lower = strategy.lower()
        
        if strategy_lower not in VectorStoreFactory._adapters:
            logger.error(f"Unsupported vector store strategy: {strategy}")
            raise ValueError(
                f"Unsupported vector store strategy: {strategy}. "
                f"Available: {', '.join(VectorStoreFactory._adapters.keys())}"
            )
        
        adapter_class = VectorStoreFactory._adapters[strategy_lower]
        logger.info(f"Creating vector store adapter: {adapter_class.__name__}")
        return adapter_class(**kwargs)
    
    @staticmethod
    def register_adapter(strategy: str, adapter_class: Type[VectorStoreAdapter]):
        """
        Register a new vector store adapter strategy
        
        Args:
            strategy: Strategy name
            adapter_class: Adapter class to register
        """
        VectorStoreFactory._adapters[strategy.lower()] = adapter_class
        logger.info(f"Registered new vector store adapter strategy: {strategy}")
    
    @staticmethod
    def get_available_strategies() -> list:
        """Get list of available vector store strategies"""
        return list(VectorStoreFactory._adapters.keys())
