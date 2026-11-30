"""conversation model confirmation

Revision ID: 0006_model_confirmation
Revises: 0005_rag
Create Date: 2026-11-28

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_model_confirmation"
down_revision: str | None = "0005_rag"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "conversation",
        sa.Column(
            "model_confirmed",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE conversation AS c
        SET model_confirmed = true
        FROM provider_config AS p
        WHERE c.provider_config_id = p.id
          AND (c.model_id IS NULL OR c.model_id = p.model)
        """
    )


def downgrade() -> None:
    op.drop_column("conversation", "model_confirmed")
