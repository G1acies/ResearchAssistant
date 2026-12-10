"""code workspaces

Revision ID: 0008_workspaces
Revises: 0007_run_logs
Create Date: 2026-12-10

"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0008_workspaces"
down_revision: str | None = "0007_run_logs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "workspace",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column(
            "is_default",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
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
            name="fk_workspace_project_id_project",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_workspace"),
    )
    op.create_index(
        "ix_workspace_project_created",
        "workspace",
        ["project_id", "created_at"],
    )

    op.add_column(
        "conversation",
        sa.Column("workspace_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_conversation_workspace_id_workspace",
        "conversation",
        "workspace",
        ["workspace_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_conversation_workspace_id",
        "conversation",
        ["workspace_id"],
    )

    op.execute(
        """
        INSERT INTO workspace (id, project_id, name, is_default, created_at, updated_at)
        SELECT gen_random_uuid(), p.id, '默认工作区', true, now(), now()
        FROM project AS p
        WHERE NOT EXISTS (
            SELECT 1 FROM workspace AS w
            WHERE w.project_id = p.id AND w.is_default = true
        )
        """
    )
    op.execute(
        """
        UPDATE conversation AS c
        SET workspace_id = w.id
        FROM workspace AS w
        WHERE w.project_id = c.project_id
          AND w.is_default = true
          AND c.workspace_id IS NULL
        """
    )


def downgrade() -> None:
    op.drop_index("ix_conversation_workspace_id", table_name="conversation")
    op.drop_constraint(
        "fk_conversation_workspace_id_workspace",
        "conversation",
        type_="foreignkey",
    )
    op.drop_column("conversation", "workspace_id")
    op.drop_index("ix_workspace_project_created", table_name="workspace")
    op.drop_table("workspace")
