"""saved_dashboards

Revision ID: f3b1c9d4e2a1
Revises: eba1e5e86ace
Create Date: 2026-11-28 20:23:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f3b1c9d4e2a1"
down_revision: Union[str, None] = "eba1e5e86ace"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "saved_dashboards",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("spec_json", sa.JSON(), nullable=False),
        sa.Column("filters_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["assistant_conversations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_saved_dashboards_id"), "saved_dashboards", ["id"], unique=False)
    op.create_index(op.f("ix_saved_dashboards_user_id"), "saved_dashboards", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_saved_dashboards_user_id"), table_name="saved_dashboards")
    op.drop_index(op.f("ix_saved_dashboards_id"), table_name="saved_dashboards")
    op.drop_table("saved_dashboards")
