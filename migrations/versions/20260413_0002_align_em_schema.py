"""align baseline tables and project lifecycle columns with ORM

Revision ID: 20260413_0002
Revises: 20260326_0001
Create Date: 2026-04-13 00:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "20260413_0002"
down_revision = "20260326_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Align legacy baseline table names to runtime ORM names.
    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'tenant_configs'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'em_tenant_configs'
                ) THEN
                    ALTER TABLE public.tenant_configs RENAME TO em_tenant_configs;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'projects'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                ) THEN
                    ALTER TABLE public.projects RENAME TO em_projects;
                END IF;
            END
            $$;
            """
        )
    )

    # Normalize project lifecycle column names expected by runtime code.
    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                      AND column_name = 'status'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                      AND column_name = 'project_status'
                ) THEN
                    ALTER TABLE public.em_projects RENAME COLUMN status TO project_status;
                END IF;
            END
            $$;
            """
        )
    )

    op.execute(
        sa.text(
            """
            ALTER TABLE public.em_projects
            ADD COLUMN IF NOT EXISTS purged_at TIMESTAMP;
            """
        )
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            ALTER TABLE public.em_projects
            DROP COLUMN IF EXISTS purged_at;
            """
        )
    )

    op.execute(
        sa.text(
            """
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                      AND column_name = 'project_status'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.columns
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                      AND column_name = 'status'
                ) THEN
                    ALTER TABLE public.em_projects RENAME COLUMN project_status TO status;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'em_projects'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'projects'
                ) THEN
                    ALTER TABLE public.em_projects RENAME TO projects;
                END IF;

                IF EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'em_tenant_configs'
                )
                AND NOT EXISTS (
                    SELECT 1
                    FROM information_schema.tables
                    WHERE table_schema = 'public'
                      AND table_name = 'tenant_configs'
                ) THEN
                    ALTER TABLE public.em_tenant_configs RENAME TO tenant_configs;
                END IF;
            END
            $$;
            """
        )
    )
