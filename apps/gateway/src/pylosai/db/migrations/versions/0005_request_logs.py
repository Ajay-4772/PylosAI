"""Add request_logs table with FORCE ROW LEVEL SECURITY.

Revision ID: 0005_request_logs
Revises: 0004_usage_records
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_request_logs"
down_revision: str | Sequence[str] | None = "0004_usage_records"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "request_logs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("request_id", sa.String(64), nullable=False),
        sa.Column("model", sa.String(128), nullable=False),
        sa.Column("provider_name", sa.String(64), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("cache_status", sa.String(16), nullable=False, server_default="MISS"),
        sa.Column("request_payload", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_request_logs_org_created", "request_logs", ["org_id", "created_at"])
    op.create_index("ix_request_logs_request_id", "request_logs", ["request_id"])

    op.execute("GRANT SELECT, INSERT, DELETE ON request_logs TO app_user;")
    op.execute("ALTER TABLE request_logs ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE request_logs FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY request_logs_tenant_isolation ON request_logs
        USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS request_logs_tenant_isolation ON request_logs;")
    op.drop_table("request_logs")
