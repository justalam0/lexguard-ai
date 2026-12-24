"""Day 6: add job progress fields, finding policy_comparison, and legal_sources table."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_day6_jobs_and_policy"
down_revision = "0004_day5_audit_verification"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("progress", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("documents", sa.Column("error_message", sa.Text(), nullable=True))
    op.add_column("documents", sa.Column("job_id", sa.String(128), nullable=True))
    op.add_column("findings", sa.Column("policy_comparison", sa.JSON(), nullable=True))

    op.create_table(
        "legal_sources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("source_key", sa.String(96), nullable=False, unique=True),
        sa.Column("authority", sa.String(120), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("url", sa.String(512), nullable=False),
        sa.Column("jurisdiction", sa.String(80), nullable=False, server_default="India"),
        sa.Column("category", sa.String(48), nullable=False),
        sa.Column("topic", sa.String(64), nullable=False),
        sa.Column("version", sa.String(64), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("retrieval_date", sa.String(32), nullable=False),
        sa.Column("effective_from", sa.String(32), nullable=True),
        sa.Column("effective_to", sa.String(32), nullable=True),
        sa.Column("validity_status", sa.String(32), nullable=False, server_default="unknown"),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("review_notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("legal_sources")
    with op.batch_alter_table("findings") as batch:
        batch.drop_column("policy_comparison")
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("job_id")
        batch.drop_column("error_message")
        batch.drop_column("progress")
