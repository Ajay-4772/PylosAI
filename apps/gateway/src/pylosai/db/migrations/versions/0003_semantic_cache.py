"""Enable pgvector extension and create semantic_cache table with RLS.

Revision ID: 0003_semantic_cache
Revises: 0002_rate_limits_budgets
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0003_semantic_cache"
down_revision: str | Sequence[str] | None = "0002_rate_limits_budgets"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector;")

    op.create_table(
        "semantic_cache",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("temperature_bucket", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("system_hash", sa.String(64), nullable=False),
        sa.Column("prompt_hash", sa.String(64), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column("response_json", postgresql.JSONB(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_semantic_cache_lookup",
        "semantic_cache",
        ["org_id", "model", "temperature_bucket", "system_hash", "expires_at"],
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON semantic_cache TO app_user;")
    op.execute("ALTER TABLE semantic_cache ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE semantic_cache FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY semantic_cache_tenant_isolation ON semantic_cache
        USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS semantic_cache_tenant_isolation ON semantic_cache;")
    op.drop_table("semantic_cache")
