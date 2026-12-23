"""Day 3: add embedding_model and indexed_at metadata columns to documents."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_day3_index_metadata"
down_revision = "0002_day2_ingestion_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("embedding_model", sa.String(128), nullable=True))
    op.add_column("documents", sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("indexed_at")
        batch.drop_column("embedding_model")
