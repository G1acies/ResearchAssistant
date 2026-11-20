"""conversation pinning

Revision ID: 0002_conversation_pinned
Revises: 0001_initial
Create Date: 2026-11-13

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_conversation_pinned"
down_revision: str | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation",
        sa.Column(
            "pinned",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_conversation_project_pinned_updated",
        "conversation",
        ["project_id", "pinned", "updated_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_conversation_project_pinned_updated", table_name="conversation")
    op.drop_column("conversation", "pinned")
