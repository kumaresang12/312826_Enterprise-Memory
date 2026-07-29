"""create core tables

Revision ID: 20260729_0001
Revises:
Create Date: 2026-07-29 00:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260729_0001"
down_revision = None
branch_labels = None
depends_on = None


def _index_exists(inspector: sa.Inspector, table_name: str, index_name: str) -> bool:
    return any(index.get("name") == index_name for index in inspector.get_indexes(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if not inspector.has_table("em_tenant_configs"):
        op.create_table(
            "em_tenant_configs",
            sa.Column("tenant_id", sa.String(), nullable=False),
            sa.Column("classification_context", sa.String(), nullable=False),
            sa.Column("tenant_name", sa.String(), nullable=False),
            sa.Column("region", sa.String(), nullable=False),
            sa.Column("model_name", sa.String(), nullable=False),
            sa.Column("embedding_model_id", sa.String(), nullable=False),
            sa.Column("litellm_mode", sa.String(), nullable=False, server_default="proxy"),
            sa.Column("litellm_api_key", sa.String(), nullable=True),
            sa.Column("litellm_proxy_url", sa.String(), nullable=True),
            sa.Column("litellm_team_id", sa.String(), nullable=True),
            sa.Column("litellm_team_key", sa.String(), nullable=True),
            sa.Column("embedding_batch_size", sa.Integer(), nullable=True, server_default="128"),
            sa.Column("embedding_max_text_chars", sa.Integer(), nullable=True, server_default="20000"),
            sa.Column("embedding_request_connect_timeout", sa.Integer(), nullable=True, server_default="10"),
            sa.Column("embedding_request_read_timeout", sa.Integer(), nullable=True, server_default="120"),
            sa.Column("embedding_request_timeout_retries", sa.Integer(), nullable=True, server_default="2"),
            sa.Column("litellm_llm_request_timeout", sa.Integer(), nullable=True, server_default="60"),
            sa.Column("chunking_strategy", sa.String(), nullable=False, server_default="paragraph"),
            sa.Column("max_chunk_size", sa.Integer(), nullable=True, server_default="500"),
            sa.Column("chunk_overlap", sa.Integer(), nullable=True, server_default="50"),
            sa.Column("paragraphs_per_chunk", sa.Integer(), nullable=True, server_default="5"),
            sa.Column("sentences_per_chunk", sa.Integer(), nullable=True, server_default="10"),
            sa.Column("min_chunk_size", sa.Integer(), nullable=True, server_default="100"),
            sa.Column("similarity_threshold", sa.Float(), nullable=True, server_default="0.3"),
            sa.Column("topic_modeling_strategy", sa.String(), nullable=False, server_default="bertopic"),
            sa.Column("n_topics", sa.Integer(), nullable=True, server_default="10"),
            sa.Column("min_cluster_size", sa.Integer(), nullable=True, server_default="5"),
            sa.Column("document_parser", sa.String(), nullable=False, server_default="fitz"),
            sa.Column("vector_store_type", sa.String(), nullable=False, server_default="postgres"),
            sa.Column("retrieval_method", sa.String(), nullable=False, server_default="semantic"),
            sa.Column("retrieval_multiplication_factor", sa.Float(), nullable=False, server_default="1.0"),
            sa.Column("rerank_chunks", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("retrieval_max_ingestion_ids", sa.Integer(), nullable=False, server_default="5"),
            sa.Column("language", sa.String(), nullable=False, server_default="en"),
            sa.Column("generate_presigned_url", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("presigned_url_expiry_minutes", sa.Integer(), nullable=False, server_default="1440"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.PrimaryKeyConstraint("tenant_id", "classification_context"),
        )

    inspector = sa.inspect(bind)
    if not inspector.has_table("em_projects"):
        op.create_table(
            "em_projects",
            sa.Column("project_id", sa.String(), nullable=False),
            sa.Column("tenant_id", sa.String(), nullable=False),
            sa.Column("project_name", sa.String(), nullable=False),
            sa.Column("description", sa.String(), nullable=True),
            sa.Column("classification_context", sa.String(), nullable=False),
            sa.Column("language", sa.String(), nullable=False, server_default="EN"),
            sa.Column("milvus_collection_name", sa.String(), nullable=False),
            sa.Column("embedding_dimension", sa.Integer(), nullable=False, server_default="1024"),
            sa.Column("project_status", sa.String(), nullable=False, server_default="ACTIVE"),
            sa.Column("purged_at", sa.DateTime(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.Column("updated_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(
                ["tenant_id", "classification_context"],
                ["em_tenant_configs.tenant_id", "em_tenant_configs.classification_context"],
                name="fk_projects_tenant",
                ondelete="CASCADE",
                onupdate="CASCADE",
            ),
            sa.PrimaryKeyConstraint("project_id"),
            sa.UniqueConstraint("milvus_collection_name"),
        )

    inspector = sa.inspect(bind)
    if inspector.has_table("em_projects") and not _index_exists(
        inspector, "em_projects", "ix_em_projects_tenant_id"
    ):
        op.create_index("ix_em_projects_tenant_id", "em_projects", ["tenant_id"], unique=False)

    inspector = sa.inspect(bind)
    if inspector.has_table("em_projects") and not _index_exists(
        inspector, "em_projects", "uq_projects_active_name_tenant_context_language"
    ):
        op.create_index(
            "uq_projects_active_name_tenant_context_language",
            "em_projects",
            ["project_name", "tenant_id", "classification_context", "language"],
            unique=True,
            postgresql_where=sa.text("project_status = 'ACTIVE'"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("em_projects"):
        project_indexes = {idx.get("name") for idx in inspector.get_indexes("em_projects")}
        if "uq_projects_active_name_tenant_context_language" in project_indexes:
            op.drop_index("uq_projects_active_name_tenant_context_language", table_name="em_projects")
        if "ix_em_projects_tenant_id" in project_indexes:
            op.drop_index("ix_em_projects_tenant_id", table_name="em_projects")
        op.drop_table("em_projects")

    inspector = sa.inspect(bind)
    if inspector.has_table("em_tenant_configs"):
        op.drop_table("em_tenant_configs")
