"""
Initialize repositories package
"""

from .tenant_config_repository import TenantConfigRepository
from .ingestion_repository import IngestionRepository

__all__ = ['TenantConfigRepository', 'IngestionRepository']
