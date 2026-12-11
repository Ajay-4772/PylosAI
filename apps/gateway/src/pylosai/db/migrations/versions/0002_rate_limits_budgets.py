"""Add rate_limit_policies and budgets tables with FORCE ROW LEVEL SECURITY.

Revision ID: 0002_rate_limits_budgets
Revises: 0001_initial_auth_rls
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_rate_limits_budgets"
down_revision: str | Sequence[str] | None = "0001_initial_auth_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_TABLES = ("rate_limit_policies", "budgets")


def upgrade() -> None:
    op.create_table(
        "rate_limit_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scope_type", sa.String(32), nullable=False),
        sa.Column("scope_id", sa.String(128), nullable=False),
        sa.Column("rpm_limit", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("tpm_limit", sa.Integer(), nullable=False, server_default="100000"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_rate_limit_policies_scope",
        "rate_limit_policies",
        ["org_id", "scope_type", "scope_id"],
        unique=True,
    )

    op.create_table(
        "budgets",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("scope_type", sa.String(32), nullable=False),
        sa.Column("scope_id", sa.String(128), nullable=False),
        sa.Column("monthly_limit_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("soft_alert_ratio", sa.Numeric(4, 3), nullable=False, server_default="0.800"),
        sa.Column("spent_usd", sa.Numeric(12, 6), nullable=False, server_default="0.000000"),
        sa.Column("period_month", sa.String(7), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_budgets_scope_period",
        "budgets",
        ["org_id", "scope_type", "scope_id", "period_month"],
        unique=True,
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON rate_limit_policies, budgets TO app_user;")

    for table in _NEW_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
            WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
            """
        )


def downgrade() -> None:
    for table in reversed(_NEW_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
    op.drop_table("budgets")
    op.drop_table("rate_limit_policies")
