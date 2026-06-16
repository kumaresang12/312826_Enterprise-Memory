"""
Chunker Factory
Factory pattern for creating chunker instances based on strategy
"""

import logging
from typing import Dict, Type

from src.reinvention_ai_enterprise_memory.core.chunkers.base_chunker import BaseChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.paragraph_chunker import ParagraphChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.sentence_chunker import SentenceChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.fixed_size_chunker import FixedSizeChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.meaningful_chunker import MeaningfulChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.recursive_chunker import RecursiveChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.hierarchical_chunker import HierarchicalChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.heading_aware_chunker import HeadingAwareChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.token_based_chunker import TokenBasedChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.semantic_chunker import SemanticChunker
from src.reinvention_ai_enterprise_memory.core.chunkers.markdown_aware_chunker import MarkdownAwareChunker

logger = logging.getLogger(__name__)


class ChunkerFactory:
    """Factory to create appropriate chunker based on strategy"""

    _chunkers: Dict[str, Type[BaseChunker]] = {
        'paragraph': ParagraphChunker,
        'sentence': SentenceChunker,
        'fixed_size': FixedSizeChunker,
        'meaningful': MeaningfulChunker,
        'recursive': RecursiveChunker,
        'hierarchical': HierarchicalChunker,
        'heading_aware': HeadingAwareChunker,
        'token_based': TokenBasedChunker,
        'semantic': SemanticChunker,
        # Default for processed Markdown: heading-driven, token-sized,
        # atomic-preserving; auto-falls back to a token window when the
        # document has < 2 headings. Replaces 7 of the strategies above.
        'markdown_aware': MarkdownAwareChunker,
    }
    
    @staticmethod
    def create_chunker(strategy: str) -> BaseChunker:
        """
        Create chunker instance based on strategy
        
        Args:
            strategy: Chunking strategy name
            
        Returns:
            BaseChunker instance
            
        Raises:
            ValueError: If strategy is not supported
        """
        strategy_lower = strategy.lower()
        
        if strategy_lower not in ChunkerFactory._chunkers:
            logger.error(f"Unsupported chunking strategy: {strategy}")
            raise ValueError(
                f"Unsupported chunking strategy: {strategy}. "
                f"Available: {', '.join(ChunkerFactory._chunkers.keys())}"
            )
        
        chunker_class = ChunkerFactory._chunkers[strategy_lower]
        logger.info(f"Creating chunker: {chunker_class.__name__}")
        return chunker_class()
    
    @staticmethod
    def register_chunker(strategy: str, chunker_class: Type[BaseChunker]):
        """
        Register a new chunker strategy
        
        Args:
            strategy: Strategy name
            chunker_class: Chunker class to register
        """
        ChunkerFactory._chunkers[strategy.lower()] = chunker_class
        logger.info(f"Registered new chunker strategy: {strategy}")
    
    @staticmethod
    def get_available_strategies() -> list:
        """Get list of available chunking strategies"""
        return list(ChunkerFactory._chunkers.keys())
