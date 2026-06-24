"""Custom retrieval strategies for the upstream Cognee server.

Import ``register_custom_retrievers()`` from this package and call it
before ``cognee.api.client.start_api_server()`` to install the hook.
"""
from .custom_retriever import register_custom_retrievers

__all__ = ["register_custom_retrievers"]
