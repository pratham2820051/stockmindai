from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CompetitorListing(Base):
    __tablename__ = "competitor_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    marketplace_name: Mapped[str] = mapped_column(String(80), nullable=False)
    competitor_product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_url: Mapped[str] = mapped_column(Text, nullable=False)
    listed_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    delivery_fee: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0.00"), nullable=False)
    effective_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)
    brand: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    specifications: Mapped[str] = mapped_column(Text, default="", nullable=False)
    size_or_variant: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    image_url: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(32), default="seller_entered", nullable=False)
    match_classification: Mapped[str] = mapped_column(String(32), default="close_alternative", nullable=False)
    match_status: Mapped[str] = mapped_column(String(32), default="proposed", nullable=False)
    match_reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
