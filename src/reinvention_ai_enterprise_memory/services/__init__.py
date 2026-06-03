"""
Initialize services package
"""

from importlib import import_module
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.reinvention_ai_enterprise_memory.services.ingestion_service import IngestionService
    from src.reinvention_ai_enterprise_memory.services.llm_answer_service import LLMAnswerService
    from src.reinvention_ai_enterprise_memory.services.llm_rerank_service import LLMRerankService
    from src.reinvention_ai_enterprise_memory.services.multi_query_retrieval_service import MultiQueryRetrievalService

__all__ = [
    'IngestionService',
    'LLMAnswerService',
    'LLMRerankService',
    'MultiQueryRetrievalService',
]


def __getattr__(name: str) -> Any:
    if name == 'IngestionService':
        return import_module(
            'src.reinvention_ai_enterprise_memory.services.ingestion_service'
        ).IngestionService
    if name == 'LLMAnswerService':
        return import_module(
            'src.reinvention_ai_enterprise_memory.services.llm_answer_service'
        ).LLMAnswerService
    if name == 'LLMRerankService':
        return import_module(
            'src.reinvention_ai_enterprise_memory.services.llm_rerank_service'
        ).LLMRerankService
    if name == 'MultiQueryRetrievalService':
        return import_module(
            'src.reinvention_ai_enterprise_memory.services.multi_query_retrieval_service'
        ).MultiQueryRetrievalService
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
