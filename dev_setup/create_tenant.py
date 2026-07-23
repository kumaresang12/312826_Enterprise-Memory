"""
Create Tenant Script
Creates a new tenant configuration with LiteLLM team setup
"""

import logging
import os
import sys
from datetime import UTC, datetime

from dotenv import load_dotenv
from typing import Optional
# Add src to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

from dev_setup.litellm_team import LiteLLMTeam
from src.reinvention_ai_enterprise_memory.models.tenant_config import TenantConfig
from src.reinvention_ai_enterprise_memory.repositories.tenant_config_repository import (
    TenantConfigRepository,
)

# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()


def create_tenant(
    tenant_id: str,
    classification_context: str,
    tenant_name: str | None = None,
    region: str = "us-east-1",
    model_name: str = "google.gemma-3-27b-it",
    embedding_model_id: str = "cohere.embed-multilingual-v3",
    chunking_strategy: str = "paragraph",
    retrieval_method: str = "semantic",
    vector_store_type: str = "milvus",
    embedding_batch_size: int = 128,
    embedding_max_text_chars: int = 20000,
    embedding_request_connect_timeout: int = 10,
    embedding_request_read_timeout: int = 120,
    embedding_request_timeout_retries: int = 2,
    litellm_llm_request_timeout: int = 60,
    retrieval_max_ingestion_ids: int = 5,
):
    """
    Create a new tenant with LiteLLM team setup

    Args:
        tenant_id: Unique tenant identifier (e.g., EMtenant1)
        classification_context: Classification context (e.g., SOP, FAQ, Policy)
        tenant_name: Human-readable tenant name
        region: AWS region
        model_name: LLM model for processing
        embedding_model_id: Embedding model identifier
        chunking_strategy: Document chunking strategy
        retrieval_method: Retrieval method (hybrid/bm25/semantic)
        vector_store_type: Vector store type (milvus/postgres)
        embedding_batch_size: Embedding batch size per request
        embedding_max_text_chars: Max chars per text sent to embedding endpoint
        embedding_request_connect_timeout: Embedding request connect timeout (seconds)
        embedding_request_read_timeout: Embedding request read timeout (seconds)
        embedding_request_timeout_retries: Number of retries on embedding read timeout
        litellm_llm_request_timeout: LLM request timeout (seconds)
        retrieval_max_ingestion_ids: Maximum ingestion IDs per retrieval request (default: 5)
    """
    try:
        logger.info(f"Creating tenant: {tenant_id}/{classification_context}")

        # Get LiteLLM configuration from environment
        # Default uses container service name for Docker networking
        litellm_proxy_url = os.getenv("LITELLM_PROXY_URL", "http://litellm:4000")
        litellm_master_key = os.getenv("LITELLM_API_KEY")

        # If running from host machine (localhost in URL), keep as-is
        # If running in container network, use service name (litellm)
        # The environment variable should be set appropriately for each context

        if not litellm_proxy_url or not litellm_master_key:
            logger.error("LITELLM_PROXY_URL and LITELLM_API_KEY must be set in environment")
            raise ValueError(
                "Missing required environment variables: LITELLM_PROXY_URL, LITELLM_API_KEY"
            )

        logger.info(f"Using LiteLLM proxy: {litellm_proxy_url}")

        secret_backend = os.getenv("LITELLM_SECRET_BACKEND", "file").strip().lower()
        if secret_backend == "file" and not os.getenv("LITELLM_SECRETS_FILE_KEY"):
            raise ValueError(
                "LITELLM_SECRETS_FILE_KEY is required when LITELLM_SECRET_BACKEND=file"
            )

        # Initialize LiteLLM team service with master key
        team_service = LiteLLMTeam(proxy_url=litellm_proxy_url, api_key=litellm_master_key)

        # Step 1: Check if team already exists
        logger.info(f"Checking if LiteLLM team exists for {tenant_id}...")
        team_info = team_service.get_team_info(tenant_id)

        if team_info:
            logger.info(f"LiteLLM team already exists for {tenant_id}")
            team_id = tenant_id
        else:
            # Step 2: Create LiteLLM team
            logger.info(f"Creating LiteLLM team for {tenant_id}...")
            team_result = team_service.create_team(
                tenant_id=tenant_id,
                team_alias=f"team-{tenant_id}",
                metadata={
                    "tenant_id": tenant_id,
                    "classification_context": classification_context,
                    "created_at": datetime.now(UTC).isoformat(),
                },
            )

            if not team_result:
                raise Exception(f"Failed to create LiteLLM team for {tenant_id}")

            team_id = team_result.get("team_id", tenant_id)
            logger.info(f"✓ Created LiteLLM team: {team_id}")

        # Step 3: Generate team API key
        logger.info(f"Generating API key for team {team_id}...")
        key_result = team_service.generate_team_key(
            team_id=team_id,
            key_alias=f"key-{tenant_id}",
            metadata={
                "tenant_id": tenant_id,
                "purpose": "embedding_generation",
                "created_at": datetime.now(UTC).isoformat(),
            },
        )

        if not key_result or "key" not in key_result:
            raise Exception(f"Failed to generate API key for team {team_id}")

        team_key = key_result["key"]
        logger.info("✓ Generated team API key")

        # Step 4: Create tenant configuration
        logger.info("Creating tenant configuration in database...")

        tenant_repo = TenantConfigRepository()

        # Check if tenant already exists
        try:
            existing_tenant = tenant_repo.get_tenant_config(tenant_id, classification_context)
            if existing_tenant:
                logger.warning(
                    f"Tenant {tenant_id}/{classification_context} already exists. Updating..."
                )

                # Update existing tenant
                existing_tenant.tenant_name = tenant_name or f"Tenant {tenant_id}"
                existing_tenant.region = region
                existing_tenant.model_name = model_name
                existing_tenant.embedding_model_id = embedding_model_id
                existing_tenant.litellm_api_key = litellm_master_key
                existing_tenant.litellm_proxy_url = litellm_proxy_url
                existing_tenant.litellm_team_id = team_id
                existing_tenant.litellm_team_key = team_key
                existing_tenant.chunking_strategy = chunking_strategy
                existing_tenant.retrieval_method = retrieval_method
                existing_tenant.vector_store_type = vector_store_type
                existing_tenant.embedding_batch_size = embedding_batch_size
                existing_tenant.embedding_max_text_chars = embedding_max_text_chars
                existing_tenant.embedding_request_connect_timeout = (
                    embedding_request_connect_timeout
                )
                existing_tenant.embedding_request_read_timeout = embedding_request_read_timeout
                existing_tenant.embedding_request_timeout_retries = (
                    embedding_request_timeout_retries
                )
                existing_tenant.litellm_llm_request_timeout = litellm_llm_request_timeout
                existing_tenant.retrieval_max_ingestion_ids = retrieval_max_ingestion_ids
                existing_tenant.is_active = True

                updated = tenant_repo.update_tenant_config(tenant_id, existing_tenant)
                if not updated:
                    raise RuntimeError(
                        "Tenant configuration update failed. "
                        "Check tenant_config_repository logs for root cause."
                    )
                logger.info("✓ Updated tenant configuration")
                return existing_tenant

        except Exception as e:
            logger.debug(f"Tenant doesn't exist, creating new: {e!s}")

        # Create new tenant configuration
        tenant_config = TenantConfig(
            tenant_id=tenant_id,
            classification_context=classification_context,
            tenant_name=tenant_name or f"Tenant {tenant_id}",
            region=region,
            model_name=model_name,
            embedding_model_id=embedding_model_id,
            litellm_mode="proxy",
            litellm_api_key=litellm_master_key,
            litellm_proxy_url=litellm_proxy_url,
            litellm_team_id=team_id,
            litellm_team_key=team_key,
            embedding_batch_size=embedding_batch_size,
            embedding_max_text_chars=embedding_max_text_chars,
            embedding_request_connect_timeout=embedding_request_connect_timeout,
            embedding_request_read_timeout=embedding_request_read_timeout,
            embedding_request_timeout_retries=embedding_request_timeout_retries,
            litellm_llm_request_timeout=litellm_llm_request_timeout,
            chunking_strategy=chunking_strategy,
            max_chunk_size=500,
            chunk_overlap=50,
            paragraphs_per_chunk=5,
            sentences_per_chunk=10,
            min_chunk_size=100,
            similarity_threshold=0.3,
            topic_modeling_strategy="bertopic",
            n_topics=10,
            min_cluster_size=5,
            document_parser="fitz",
            vector_store_type=vector_store_type,
            retrieval_method=retrieval_method,
            retrieval_max_ingestion_ids=retrieval_max_ingestion_ids,
            is_active=True,
        )

        created = tenant_repo.create_tenant_config(tenant_config)
        if not created:
            raise RuntimeError(
                "Tenant configuration create failed. "
                "Check tenant_config_repository logs for root cause."
            )
        logger.info("✓ Created tenant configuration in database")

        # Step 5: Summary
        logger.info("\n" + "=" * 60)
        logger.info("TENANT CREATED SUCCESSFULLY")
        logger.info("=" * 60)
        logger.info(f"Tenant ID:              {tenant_id}")
        logger.info(f"Classification Context: {classification_context}")
        logger.info(f"Tenant Name:            {tenant_config.tenant_name}")
        logger.info(f"Region:                 {region}")
        logger.info(f"Model Name:             {model_name}")
        logger.info(f"Embedding Model:        {embedding_model_id}")
        logger.info(f"Chunking Strategy:      {chunking_strategy}")
        logger.info(f"Retrieval Method:       {retrieval_method}")
        logger.info(f"Vector Store:           {vector_store_type}")
        logger.info(f"Embedding Batch Size:   {embedding_batch_size}")
        logger.info(f"Embedding Max Chars:    {embedding_max_text_chars}")
        logger.info(f"Emb Connect Timeout:    {embedding_request_connect_timeout}s")
        logger.info(f"Emb Read Timeout:       {embedding_request_read_timeout}s")
        logger.info(f"Emb Timeout Retries:    {embedding_request_timeout_retries}")
        logger.info(f"LLM Request Timeout:    {litellm_llm_request_timeout}s")
        logger.info(f"Retrieval Max IDs:      {retrieval_max_ingestion_ids}")
        logger.info(f"LiteLLM Team ID:        {team_id}")
        logger.info(f"LiteLLM Team Key:       {team_key[:20]}...{team_key[-10:]}")
        logger.info("=" * 60)

        return tenant_config

    except Exception as e:
        logger.error(f"Failed to create tenant: {e!s}", exc_info=True)
        raise


def main():
    """Main function for interactive tenant creation"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Create a new tenant with LiteLLM team setup",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Create a tenant with defaults
  python create_tenant.py --tenant-id EMtenant1 --context SOP

  # Create a tenant with custom settings
  python create_tenant.py --tenant-id EMtenant1 --context FAQ --name "FAQ Tenant" --model google.gemma-3-27b-it

  # Create a tenant with BM25 retrieval
  python create_tenant.py --tenant-id EMtenant2 --context Policy --retrieval bm25
        """,
    )

    parser.add_argument(
        "--tenant-id", required=True, help="Unique tenant identifier (e.g., EMtenant1)"
    )

    parser.add_argument(
        "--context", required=True, help="Classification context (e.g., SOP, FAQ, Policy)"
    )

    parser.add_argument("--name", help="Human-readable tenant name (default: Tenant <tenant_id>)")

    parser.add_argument("--region", default="us-east-1", help="AWS region (default: us-east-1)")

    parser.add_argument(
        "--model",
        default="google.gemma-3-27b-it",
        help="LLM model name (default: google.gemma-3-27b-it)",
    )

    parser.add_argument(
        "--embedding",
        default="cohere.embed-multilingual-v3",
        help="Embedding model ID (default: cohere.embed-multilingual-v3)",
    )

    parser.add_argument(
        "--chunking",
        default="paragraph",
        choices=[
            "paragraph",
            "sentence",
            "fixed_size",
            "meaningful",
            "recursive",
            "semantic",
            "heading_aware",
            "hierarchical",
            "token_based",
        ],
        help="Chunking strategy (default: paragraph)",
    )

    parser.add_argument(
        "--retrieval",
        default="semantic",
        choices=["hybrid", "semantic"],
        help="Retrieval method (default: semantic)",
    )

    parser.add_argument(
        "--vector-store",
        default="milvus",
        choices=["milvus", "postgres"],
        help="Vector store type (default: milvus)",
    )

    parser.add_argument(
        "--embedding-batch-size",
        type=int,
        default=128,
        help="Embedding batch size per request (default: 128)",
    )

    parser.add_argument(
        "--embedding-max-text-chars",
        type=int,
        default=20000,
        help="Max chars per text for embeddings (default: 20000)",
    )

    parser.add_argument(
        "--embedding-connect-timeout",
        type=int,
        default=10,
        help="Embedding connect timeout in seconds (default: 10)",
    )

    parser.add_argument(
        "--embedding-read-timeout",
        type=int,
        default=120,
        help="Embedding read timeout in seconds (default: 120)",
    )

    parser.add_argument(
        "--embedding-timeout-retries",
        type=int,
        default=2,
        help="Embedding timeout retries (default: 2)",
    )

    parser.add_argument(
        "--llm-request-timeout",
        type=int,
        default=60,
        help="LLM request timeout in seconds (default: 60)",
    )

    parser.add_argument(
        "--max-ingestion-ids",
        type=int,
        default=5,
        help="Maximum ingestion IDs per retrieval request (default: 5)",
        dest="retrieval_max_ingestion_ids",
    )

    args = parser.parse_args()

    try:
        create_tenant(
            tenant_id=args.tenant_id,
            classification_context=args.context,
            tenant_name=args.name,
            region=args.region,
            model_name=args.model,
            embedding_model_id=args.embedding,
            chunking_strategy=args.chunking,
            retrieval_method=args.retrieval,
            vector_store_type=args.vector_store,
            embedding_batch_size=args.embedding_batch_size,
            embedding_max_text_chars=args.embedding_max_text_chars,
            embedding_request_connect_timeout=args.embedding_connect_timeout,
            embedding_request_read_timeout=args.embedding_read_timeout,
            embedding_request_timeout_retries=args.embedding_timeout_retries,
            litellm_llm_request_timeout=args.llm_request_timeout,
            retrieval_max_ingestion_ids=args.retrieval_max_ingestion_ids,
        )

        logger.info("\n✓ Tenant setup complete! You can now use the ingestion API.")

    except Exception as e:
        logger.error(f"\n✗ Failed to create tenant: {e!s}")
        sys.exit(1)


if __name__ == "__main__":
    main()
