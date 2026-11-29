"""competitor_image_url

Revision ID: b2d9f4c81e03
Revises: a7c4e9b2d105
Create Date: 2026-11-29 02:06:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b2d9f4c81e03"
down_revision: Union[str, None] = "a7c4e9b2d105"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "competitor_listings",
        sa.Column("image_url", sa.Text(), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("competitor_listings", "image_url")
