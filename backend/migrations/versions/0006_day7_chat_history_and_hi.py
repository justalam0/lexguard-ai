"""Day 7: add chat_messages table and EN/HI explanation columns."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_day7_chat_history_and_hi"
down_revision = "0005_day6_jobs_and_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audits", sa.Column("summary_hi", sa.Text(), nullable=True))
    op.add_column("findings", sa.Column("rationale_hi", sa.Text(), nullable=True))
    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("owner_id", sa.String(36), nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("language", sa.String(8), nullable=False, server_default="en"),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hi", sa.Text(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="supported"),
        sa.Column("claims", sa.JSON(), nullable=False),
        sa.Column("citations", sa.JSON(), nullable=False),
        sa.Column("requires_review", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("chat_messages")
    with op.batch_alter_table("findings") as batch:
        batch.drop_column("rationale_hi")
    with op.batch_alter_table("audits") as batch:
        batch.drop_column("summary_hi")
