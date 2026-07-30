"""add test column to em_projects

Revision ID: 20260730_0002
Revises: 20260729_0001
Create Date: 2026-07-30 00:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260730_0002"
down_revision = "20260729_0001"
branch_labels = None
depends_on = None


def _column_exists(inspector: sa.Inspector, table_name: str, column_name: str) -> bool:
    return any(column.get("name") == column_name for column in inspector.get_columns(table_name))


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("em_projects") and not _column_exists(
        inspector, "em_projects", "alembic_test_column"
    ):
        op.add_column(
            "em_projects",
            sa.Column("alembic_test_column", sa.String(length=128), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if inspector.has_table("em_projects") and _column_exists(
        inspector, "em_projects", "alembic_test_column"
    ):
        op.drop_column("em_projects", "alembic_test_column")
