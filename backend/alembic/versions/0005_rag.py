"""rag chunks and embeddings

Revision ID: 0005_rag
Revises: 0004_parse_tasks
Create Date: 2026-11-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0005_rag"
down_revision: str | None = "0004_parse_tasks"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.add_column(
        "conversation",
        sa.Column("use_rag", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column("paper", sa.Column("index_error", sa.Text(), nullable=True))
    op.add_column(
        "paper",
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "embedding_config",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "protocol",
            sa.String(length=32),
            server_default=sa.text("'openai_compatible'"),
            nullable=False,
        ),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column("dimensions", sa.Integer(), nullable=False),
        sa.Column(
            "batch_size", sa.Integer(), server_default=sa.text("10"), nullable=False
        ),
        sa.Column(
            "is_default", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_embedding_config_project_id_project",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_embedding_config"),
    )
    op.create_index(
        "ix_embedding_config_project_default",
        "embedding_config",
        ["project_id", "is_default"],
    )

    op.create_table(
        "chunk",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("paper_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("parent_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "kind", sa.String(length=16), server_default=sa.text("'child'"), nullable=False
        ),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("page_start", sa.Integer(), nullable=False),
        sa.Column("page_end", sa.Integer(), nullable=False),
        sa.Column(
            "section_path",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "block_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("ord", sa.Integer(), nullable=False),
        sa.Column("tsv", postgresql.TSVECTOR(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["paper_id"],
            ["paper.id"],
            name="fk_chunk_paper_id_paper",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["chunk.id"],
            name="fk_chunk_parent_id_chunk",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["project.id"],
            name="fk_chunk_project_id_project",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chunk"),
    )
    op.create_index("ix_chunk_paper_ord", "chunk", ["paper_id", "ord"])
    op.create_index("ix_chunk_project_kind", "chunk", ["project_id", "kind"])
    op.create_index("ix_chunk_tsv", "chunk", ["tsv"], postgresql_using="gin")
    op.create_index(
        "ix_chunk_text_trgm",
        "chunk",
        ["text"],
        postgresql_using="gin",
        postgresql_ops={"text": "gin_trgm_ops"},
    )

    op.create_table(
        "chunk_embedding",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("embedding_config_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("embedding", Vector(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["chunk_id"],
            ["chunk.id"],
            name="fk_chunk_embedding_chunk_id_chunk",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["embedding_config_id"],
            ["embedding_config.id"],
            name="fk_chunk_embedding_embedding_config_id_embedding_config",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_chunk_embedding"),
        sa.UniqueConstraint(
            "chunk_id",
            "embedding_config_id",
            name="uq_chunk_embedding_chunk_config",
        ),
    )
    op.create_index(
        "ix_chunk_embedding_config", "chunk_embedding", ["embedding_config_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_chunk_embedding_config", table_name="chunk_embedding")
    op.drop_table("chunk_embedding")
    op.drop_index("ix_chunk_text_trgm", table_name="chunk")
    op.drop_index("ix_chunk_tsv", table_name="chunk")
    op.drop_index("ix_chunk_project_kind", table_name="chunk")
    op.drop_index("ix_chunk_paper_ord", table_name="chunk")
    op.drop_table("chunk")
    op.drop_index("ix_embedding_config_project_default", table_name="embedding_config")
    op.drop_table("embedding_config")
    op.drop_column("paper", "indexed_at")
    op.drop_column("paper", "index_error")
    op.drop_column("conversation", "use_rag")
