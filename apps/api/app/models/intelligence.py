from datetime import date, datetime, timezone
from decimal import Decimal
from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, JSON, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReturnRequest(Base):
    __tablename__ = "returns"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    request_type: Mapped[str] = mapped_column(String(20), default="return", server_default="return", nullable=False)  # return, exchange
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="requested", nullable=False, index=True)  # requested, approved, rejected, received, inspecting, inspected, restocked, completed
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    inspected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    customer_notes: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    image_urls_json: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    seller_decision_reason: Mapped[str] = mapped_column(Text, default="", server_default="", nullable=False)
    mock_refund_status: Mapped[str] = mapped_column(String(32), default="not_applicable", server_default="not_applicable", nullable=False)
    mock_refund_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), server_default="0.00", nullable=False)
    exchange_status: Mapped[str] = mapped_column(String(32), default="none", server_default="none", nullable=False)
    status_history_json: Mapped[list] = mapped_column(JSON, default=list, server_default="[]", nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True, index=True)
    is_demo_data: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    order: Mapped["Order"] = relationship("Order")
    items: Mapped[list["ReturnItem"]] = relationship("ReturnItem", back_populates="return_request", cascade="all, delete-orphan")


class ReturnItem(Base):
    __tablename__ = "return_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    return_id: Mapped[int] = mapped_column(ForeignKey("returns.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    order_item_id: Mapped[int | None] = mapped_column(ForeignKey("order_items.id"), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    condition: Mapped[str] = mapped_column(String(40), default="pending_inspection", nullable=False)  # pending_inspection, good, minor_defect, damaged
    inspection_outcome: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)  # pending, resellable, refurbish, scrap
    resellable_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_resale_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    restocked_to_inventory: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    replacement_product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    replacement_variant_id: Mapped[int | None] = mapped_column(ForeignKey("product_variants.id"), nullable=True)
    replacement_reserved: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false", nullable=False)

    return_request: Mapped["ReturnRequest"] = relationship("ReturnRequest", back_populates="items")
    product: Mapped["Product"] = relationship("Product", foreign_keys=[product_id])
    replacement_product: Mapped["Product | None"] = relationship("Product", foreign_keys=[replacement_product_id])


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    source_name: Mapped[str] = mapped_column(String(120), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    records_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)
    summary_json: Mapped[dict] = mapped_column(JSON, default=dict)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class SalesAggregate(Base):
    __tablename__ = "sales_aggregates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id", ondelete="SET NULL"), nullable=True)
    sku: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    product_name: Mapped[str] = mapped_column(String(200), nullable=False)
    category_name: Mapped[str] = mapped_column(String(100), nullable=False)
    period_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    units_sold: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    revenue: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"), nullable=False)
    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    source: Mapped[str] = mapped_column(String(40), default="hadoop_import", nullable=False)


class ForecastRun(Base):
    __tablename__ = "forecast_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    model_version: Mapped[str] = mapped_column(String(40), nullable=False)
    horizon_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    wape: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_mae: Mapped[float | None] = mapped_column(Float, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    results: Mapped[list["ForecastResult"]] = relationship("ForecastResult", back_populates="run", cascade="all, delete-orphan")


class ForecastResult(Base):
    __tablename__ = "forecast_results"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("forecast_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    forecast_units: Mapped[float] = mapped_column(Float, nullable=False)
    daily_breakdown_json: Mapped[list] = mapped_column(JSON, default=list)
    data_sufficiency: Mapped[str] = mapped_column(String(32), default="sufficient", nullable=False)
    explanation: Mapped[str] = mapped_column(Text, default="")

    run: Mapped["ForecastRun"] = relationship("ForecastRun", back_populates="results")
    product: Mapped["Product"] = relationship("Product")


class ReturnPrediction(Base):
    __tablename__ = "return_predictions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    risk_score: Mapped[float] = mapped_column(Float, nullable=False)
    risk_level: Mapped[str] = mapped_column(String(20), nullable=False)  # low, medium, high
    model_label: Mapped[str] = mapped_column(String(80), default="baseline_simulated", nullable=False)
    is_simulated: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    top_reasons_json: Mapped[list] = mapped_column(JSON, default=list)
    recommended_actions_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    product: Mapped["Product"] = relationship("Product")


class InventoryRecommendation(Base):
    __tablename__ = "inventory_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    current_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    forecast_demand: Mapped[float] = mapped_column(Float, nullable=False)
    safety_stock: Mapped[int] = mapped_column(Integer, nullable=False)
    inbound_units: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    expected_resellable_returns: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    reorder_without_returns: Mapped[int] = mapped_column(Integer, nullable=False)
    recommended_reorder: Mapped[int] = mapped_column(Integer, nullable=False)
    status_flag: Mapped[str] = mapped_column(String(32), default="healthy", nullable=False)  # stockout_risk, reorder_needed, healthy, overstock_risk
    explanation: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    product: Mapped["Product"] = relationship("Product")
