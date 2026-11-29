"""competitor_listings

Revision ID: a7c4e9b2d105
Revises: f3b1c9d4e2a1
Create Date: 2026-11-29 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a7c4e9b2d105"
down_revision: Union[str, None] = "f3b1c9d4e2a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "competitor_listings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("marketplace_name", sa.String(length=80), nullable=False),
        sa.Column("competitor_product_name", sa.String(length=255), nullable=False),
        sa.Column("product_url", sa.Text(), nullable=False),
        sa.Column("listed_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column("effective_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=8), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=False),
        sa.Column("specifications", sa.Text(), nullable=False),
        sa.Column("size_or_variant", sa.String(length=80), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("verification_status", sa.String(length=32), nullable=False),
        sa.Column("match_classification", sa.String(length=32), nullable=False),
        sa.Column("match_status", sa.String(length=32), nullable=False),
        sa.Column("match_reason", sa.Text(), nullable=False),
        sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_competitor_listings_id"), "competitor_listings", ["id"], unique=False)
    op.create_index(op.f("ix_competitor_listings_product_id"), "competitor_listings", ["product_id"], unique=False)
    op.create_index(op.f("ix_competitor_listings_user_id"), "competitor_listings", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_competitor_listings_user_id"), table_name="competitor_listings")
    op.drop_index(op.f("ix_competitor_listings_product_id"), table_name="competitor_listings")
    op.drop_index(op.f("ix_competitor_listings_id"), table_name="competitor_listings")
    op.drop_table("competitor_listings")
