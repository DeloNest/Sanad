"""v450_knowledge_rag: add knowledge_chunks table and knowledge_fts virtual table.

Revision ID: 5c21d8e3f9a2
Revises: 4b10c9d2e7f1
Create Date: 2026-12-29 23:55:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5c21d8e3f9a2"
down_revision: str | Sequence[str] | None = "4b10c9d2e7f1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "knowledge_chunks" not in tables:
        op.create_table(
            "knowledge_chunks",
            sa.Column("id", sa.String(), nullable=False),
            sa.Column("file_id", sa.String(), nullable=True),
            sa.Column("source_name", sa.String(), nullable=False),
            sa.Column("workspace", sa.String(), nullable=False, server_default="general"),
            sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("content_norm", sa.Text(), nullable=False),
            sa.Column("embedding_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.String(), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_knowledge_chunks_file_id", "knowledge_chunks", ["file_id"])
        op.create_index("ix_knowledge_chunks_workspace", "knowledge_chunks", ["workspace"])

    op.execute(
        """
        CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
            content_norm,
            source_norm,
            content='',
            contentless_delete=1,
            tokenize='unicode61 remove_diacritics 2'
        );
        """
    )
    op.execute(
        """
        CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge_chunks BEGIN
            DELETE FROM knowledge_fts WHERE rowid = old.rowid;
        END;
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS knowledge_ad;")
    op.execute("DROP TABLE IF EXISTS knowledge_fts;")
    op.execute("DROP TABLE IF EXISTS knowledge_chunks;")
