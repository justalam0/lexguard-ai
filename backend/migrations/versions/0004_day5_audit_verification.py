"""Day 5: add verification, prompt-injection, and citation-span fields."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004_day5_audit_verification"
down_revision = "0003_day3_index_metadata"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("audits", sa.Column("findings_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("audits", sa.Column("high_risk_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("audits", sa.Column("dropped_claims_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("audits", sa.Column("prompt_injection_flags", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("audits", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("findings", sa.Column("title", sa.String(255), nullable=False, server_default=""))
    op.add_column("findings", sa.Column("finding_type", sa.String(32), nullable=False, server_default="risk"))
    op.add_column("findings", sa.Column("evidence_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("findings", sa.Column("citation_ids", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("findings", sa.Column("raw_quote", sa.Text(), nullable=False, server_default=""))
    op.add_column("findings", sa.Column("support_status", sa.String(32), nullable=False, server_default="supported"))
    op.add_column("findings", sa.Column("verification_reason", sa.Text(), nullable=False, server_default=""))

    op.add_column("claims", sa.Column("audit_id", sa.String(36), nullable=True))
    op.add_column("claims", sa.Column("verification_reason", sa.Text(), nullable=False, server_default=""))

    op.add_column("citations", sa.Column("spans", sa.JSON(), nullable=False, server_default="[]"))
    op.add_column("citations", sa.Column("ocr_uncertain", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("citations") as batch:
        batch.drop_column("ocr_uncertain")
        batch.drop_column("spans")

    with op.batch_alter_table("claims") as batch:
        batch.drop_column("verification_reason")
        batch.drop_column("audit_id")

    with op.batch_alter_table("findings") as batch:
        batch.drop_column("verification_reason")
        batch.drop_column("support_status")
        batch.drop_column("raw_quote")
        batch.drop_column("citation_ids")
        batch.drop_column("evidence_ids")
        batch.drop_column("finding_type")
        batch.drop_column("title")

    with op.batch_alter_table("audits") as batch:
        batch.drop_column("completed_at")
        batch.drop_column("prompt_injection_flags")
        batch.drop_column("dropped_claims_count")
        batch.drop_column("high_risk_count")
        batch.drop_column("findings_count")
