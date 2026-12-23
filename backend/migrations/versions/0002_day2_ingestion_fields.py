"""Day 2: add OCR metadata, page dimensions, and clause chunk fields."""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_day2_ingestion_fields"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("ocr_pages_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("documents", sa.Column("has_uncertain_ocr", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("documents", sa.Column("warnings", sa.JSON(), nullable=False, server_default="[]"))

    op.add_column("extraction_lines", sa.Column("block_number", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("extraction_lines", sa.Column("page_width", sa.Float(), nullable=False, server_default="595.0"))
    op.add_column("extraction_lines", sa.Column("page_height", sa.Float(), nullable=False, server_default="842.0"))
    op.add_column("extraction_lines", sa.Column("source_kind", sa.String(16), nullable=False, server_default="digital"))
    op.add_column("extraction_lines", sa.Column("is_uncertain", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.add_column("chunks", sa.Column("clause_heading", sa.String(255), nullable=True))
    op.add_column("chunks", sa.Column("clause_number", sa.String(64), nullable=True))
    op.add_column("chunks", sa.Column("token_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("chunks", sa.Column("has_uncertain_ocr", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("chunks", sa.Column("content_hash", sa.String(64), nullable=False, server_default=""))


def downgrade() -> None:
    with op.batch_alter_table("chunks") as batch:
        batch.drop_column("content_hash")
        batch.drop_column("has_uncertain_ocr")
        batch.drop_column("token_count")
        batch.drop_column("clause_number")
        batch.drop_column("clause_heading")

    with op.batch_alter_table("extraction_lines") as batch:
        batch.drop_column("is_uncertain")
        batch.drop_column("source_kind")
        batch.drop_column("page_height")
        batch.drop_column("page_width")
        batch.drop_column("block_number")

    with op.batch_alter_table("documents") as batch:
        batch.drop_column("warnings")
        batch.drop_column("has_uncertain_ocr")
        batch.drop_column("ocr_pages_count")
