"""Phase 1: add role column to users table for admin RBAC on global policy KB writes."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_phase1_user_role"
down_revision = "0006_day7_chat_history_and_hi"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("role", sa.String(24), nullable=False, server_default="user"))


def downgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.drop_column("role")
