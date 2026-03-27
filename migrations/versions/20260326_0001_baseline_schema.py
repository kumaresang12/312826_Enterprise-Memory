"""baseline schema for tenant and project tables

Revision ID: 20260326_0001
Revises:
Create Date: 2026-03-26 00:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260326_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tenant_configs",
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("classification_context", sa.String(), nullable=False),
        sa.Column("tenant_name", sa.String(), nullable=False),
        sa.Column("region", sa.String(), nullable=False),
        sa.Column("model_name", sa.String(), nullable=False),
        sa.Column("embedding_model_id", sa.String(), nullable=False),
        sa.Column("litellm_mode", sa.String(), nullable=False, server_default=sa.text("'proxy'")),
        sa.Column("litellm_api_key", sa.String(), nullable=True),
        sa.Column("litellm_proxy_url", sa.String(), nullable=True),
        sa.Column("litellm_team_id", sa.String(), nullable=True),
        sa.Column("litellm_team_key", sa.String(), nullable=True),
        sa.Column("embedding_batch_size", sa.Integer(), nullable=True, server_default=sa.text("128")),
        sa.Column("embedding_max_text_chars", sa.Integer(), nullable=True, server_default=sa.text("20000")),
        sa.Column(
            "embedding_request_connect_timeout",
            sa.Integer(),
            nullable=True,
            server_default=sa.text("10"),
        ),
        sa.Column(
            "embedding_request_read_timeout",
            sa.Integer(),
            nullable=True,
            server_default=sa.text("120"),
        ),
        sa.Column(
            "embedding_request_timeout_retries",
            sa.Integer(),
            nullable=True,
            server_default=sa.text("2"),
        ),
        sa.Column("litellm_llm_request_timeout", sa.Integer(), nullable=True, server_default=sa.text("60")),
        sa.Column("chunking_strategy", sa.String(), nullable=False, server_default=sa.text("'paragraph'")),
        sa.Column("max_chunk_size", sa.Integer(), nullable=True, server_default=sa.text("500")),
        sa.Column("chunk_overlap", sa.Integer(), nullable=True, server_default=sa.text("50")),
        sa.Column("paragraphs_per_chunk", sa.Integer(), nullable=True, server_default=sa.text("5")),
        sa.Column("sentences_per_chunk", sa.Integer(), nullable=True, server_default=sa.text("10")),
        sa.Column("min_chunk_size", sa.Integer(), nullable=True, server_default=sa.text("100")),
        sa.Column("similarity_threshold", sa.Float(), nullable=True, server_default=sa.text("0.3")),
        sa.Column("topic_modeling_strategy", sa.String(), nullable=False, server_default=sa.text("'bertopic'")),
        sa.Column("n_topics", sa.Integer(), nullable=True, server_default=sa.text("10")),
        sa.Column("min_cluster_size", sa.Integer(), nullable=True, server_default=sa.text("5")),
        sa.Column("document_parser", sa.String(), nullable=False, server_default=sa.text("'fitz'")),
        sa.Column("vector_store_type", sa.String(), nullable=False, server_default=sa.text("'postgres'")),
        sa.Column("retrieval_method", sa.String(), nullable=False, server_default=sa.text("'semantic'")),
        sa.Column(
            "retrieval_multiplication_factor",
            sa.Float(),
            nullable=False,
            server_default=sa.text("1.0"),
        ),
        sa.Column("rerank_chunks", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("tenant_id", "classification_context"),
    )

    op.create_table(
        "projects",
        sa.Column("project_id", sa.String(), nullable=False),
        sa.Column("tenant_id", sa.String(), nullable=False),
        sa.Column("project_name", sa.String(), nullable=False),
        sa.Column("description", sa.String(), nullable=True),
        sa.Column("classification_context", sa.String(), nullable=False),
        sa.Column("language", sa.String(), nullable=False, server_default=sa.text("'EN'")),
        sa.Column("milvus_collection_name", sa.String(), nullable=False),
        sa.Column("embedding_dimension", sa.Integer(), nullable=False, server_default=sa.text("1024")),
        sa.Column("status", sa.String(), nullable=False, server_default=sa.text("'ACTIVE'")),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id", "classification_context"],
            ["tenant_configs.tenant_id", "tenant_configs.classification_context"],
            name="fk_projects_tenant",
            ondelete="CASCADE",
            onupdate="CASCADE",
        ),
        sa.PrimaryKeyConstraint("project_id"),
        sa.UniqueConstraint("milvus_collection_name"),
    )

    op.create_index("ix_projects_tenant_id", "projects", ["tenant_id"], unique=False)
    op.create_index(
        "uq_projects_active_name_tenant_context_language",
        "projects",
        ["project_name", "tenant_id", "classification_context", "language"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )


def downgrade() -> None:
    op.drop_index("uq_projects_active_name_tenant_context_language", table_name="projects")
    op.drop_index("ix_projects_tenant_id", table_name="projects")
    op.drop_table("projects")
    op.drop_table("tenant_configs")
