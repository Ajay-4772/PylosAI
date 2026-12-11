"""Add user password_hash, soft-delete deleted_at, and user_sessions with RLS.

Revision ID: 0006_auth_sessions
Revises: 0005_request_logs
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006_auth_sessions"
down_revision: str | Sequence[str] | None = "0005_request_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("password_hash", sa.String(256), nullable=True))
    op.add_column("users", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "user_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("refresh_token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_user_sessions_refresh_token_hash",
        "user_sessions",
        ["refresh_token_hash"],
        unique=True,
    )

    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON user_sessions TO app_user;")
    op.execute("ALTER TABLE user_sessions ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE user_sessions FORCE ROW LEVEL SECURITY;")
    op.execute(
        """
        CREATE POLICY user_sessions_tenant_isolation ON user_sessions
        USING (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid)
        WITH CHECK (org_id = NULLIF(current_setting('app.current_org_id', true), '')::uuid);
        """
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS user_sessions_tenant_isolation ON user_sessions;")
    op.drop_table("user_sessions")
    op.drop_column("users", "deleted_at")
    op.drop_column("users", "password_hash")
