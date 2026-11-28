from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.ml.forecaster import run_demand_forecast
from app.models.catalog import Category, Product
from app.models.commerce import Order, OrderItem
from app.models.intelligence import ForecastResult, ForecastRun, ReturnRequest
from app.models.phase5 import MarketingCampaign, PriceChangeLog
from app.schemas.dashboard import DATE_RANGE_TO_DAYS, DashboardFilters, DashboardSpec
from app.services.analytics_service import (
    get_bottom_products,
    get_category_performance,
    get_customer_analytics,
    get_sales_trends,
    get_top_products,
)
from app.services.inventory_service import generate_inventory_recommendations
from app.services.pricing_service import analyze_product_pricing
from app.services.returns_service import get_return_analytics


def _pct_change(current: float, previous: float) -> float:
    if previous == 0:
        return 100.0 if current > 0 else 0.0
    return round(((current - previous) / previous) * 100.0, 1)


def get_revenue_summary(db: Session, days: int = 30) -> Dict[str, Any]:
    now = datetime.now(timezone.utc)
    curr_start = now - timedelta(days=days)
    prev_start = now - timedelta(days=days * 2)

    curr_orders = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.status != "cancelled", Order.created_at >= curr_start)
        .all()
    )
    prev_orders = (
        db.query(Order)
        .filter(Order.status != "cancelled", Order.created_at >= prev_start, Order.created_at < curr_start)
        .all()
    )

    total_rev = round(sum(float(o.total_amount) for o in curr_orders), 2)
    total_orders = len(curr_orders)
    units_sold = sum(sum(i.quantity for i in o.items) for o in curr_orders)
    aov = round(total_rev / total_orders, 2) if total_orders else 0.0

    prev_rev = sum(float(o.total_amount) for o in prev_orders)
    prev_count = len(prev_orders)

    active_products = db.query(func.count(Product.id)).filter(Product.is_active == True).scalar() or 0
    low_stock_products = (
        db.query(func.count(Product.id))
        .filter(Product.is_active == True, Product.stock_quantity <= Product.reorder_point)
        .scalar()
        or 0
    )
    ret_stats = get_return_analytics(db)

    return {
        "total_revenue": total_rev,
        "total_orders": total_orders,
        "units_sold": units_sold,
        "average_order_value": aov,
        "active_products": int(active_products),
        "low_stock_products": int(low_stock_products),
        "total_returns": int(ret_stats.get("total_returns", 0)),
        "resellable_returns": int(ret_stats.get("resellable_pending_restock", 0)),
        "revenue_change_pct": _pct_change(total_rev, prev_rev),
        "orders_change_pct": _pct_change(float(total_orders), float(prev_count)),
    }


def get_period_comparison(db: Session, days: int = 7) -> List[Dict[str, Any]]:
    now = datetime.now(timezone.utc)
    curr_start = (now - timedelta(days=days - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    prev_start = curr_start - timedelta(days=days)

    curr_orders = (
        db.query(Order)
        .filter(Order.status != "cancelled", Order.created_at >= curr_start)
        .all()
    )
    prev_orders = (
        db.query(Order)
        .filter(Order.status != "cancelled", Order.created_at >= prev_start, Order.created_at < curr_start)
        .all()
    )

    curr_by_offset: Dict[int, Dict[str, Any]] = {i: {"rev": 0.0, "orders": 0} for i in range(days)}
    prev_by_offset: Dict[int, Dict[str, Any]] = {i: {"rev": 0.0, "orders": 0} for i in range(days)}

    for o in curr_orders:
        dt = o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)
        idx = (dt.date() - curr_start.date()).days
        if 0 <= idx < days:
            curr_by_offset[idx]["rev"] += float(o.total_amount)
            curr_by_offset[idx]["orders"] += 1

    for o in prev_orders:
        dt = o.created_at if o.created_at.tzinfo else o.created_at.replace(tzinfo=timezone.utc)
        idx = (dt.date() - prev_start.date()).days
        if 0 <= idx < days:
            prev_by_offset[idx]["rev"] += float(o.total_amount)
            prev_by_offset[idx]["orders"] += 1

    series: List[Dict[str, Any]] = []
    for i in range(days):
        day_label = (curr_start + timedelta(days=i)).strftime("%b %d")
        series.append(
            {
                "period": day_label,
                "current_revenue": round(curr_by_offset[i]["rev"], 2),
                "previous_revenue": round(prev_by_offset[i]["rev"], 2),
                "current_orders": curr_by_offset[i]["orders"],
                "previous_orders": prev_by_offset[i]["orders"],
            }
        )
    return series


def _filter_by_category(rows: List[Dict[str, Any]], category: Optional[str]) -> List[Dict[str, Any]]:
    if not category:
        return rows
    cat_lower = category.strip().lower()
    return [r for r in rows if cat_lower in str(r.get("category", "")).lower()]


def hydrate_data_source(
    db: Session,
    data_source_id: str,
    days: int = 30,
    limit: int = 10,
    category: Optional[str] = None,
) -> Any:
    safe_limit = max(1, min(int(limit), 50))

    if data_source_id == "revenue_summary":
        return get_revenue_summary(db, days=days)

    if data_source_id == "daily_revenue":
        granularity = "weekly" if days >= 60 else "daily"
        return get_sales_trends(db, granularity=granularity, days=days)

    if data_source_id == "period_comparison":
        comp_days = min(days, 30)
        return get_period_comparison(db, days=comp_days)

    if data_source_id == "top_products":
        rows = get_top_products(db, limit=50, days=days)
        return _filter_by_category(rows, category)[:safe_limit]

    if data_source_id == "bottom_products":
        rows = get_bottom_products(db, limit=50, days=days)
        return _filter_by_category(rows, category)[:safe_limit]

    if data_source_id == "category_contribution":
        return get_category_performance(db)

    if data_source_id == "customer_metrics":
        return get_customer_analytics(db, days=days)

    if data_source_id == "inventory_alerts":
        q = (
            db.query(Product)
            .filter(Product.is_active == True, Product.stock_quantity <= Product.reorder_point)
            .order_by(Product.stock_quantity.asc())
        )
        if category:
            q = q.join(Category).filter(Category.name.ilike(f"%{category}%"))
        rows = q.limit(safe_limit).all()
        return [
            {
                "sku": p.sku,
                "name": p.name,
                "stock_quantity": p.stock_quantity,
                "reorder_point": p.reorder_point,
                "price": float(p.price),
                "status": "Out of Stock" if p.stock_quantity == 0 else "Low Stock",
            }
            for p in rows
        ]

    if data_source_id == "demand_forecast":
        latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
        if not latest_run:
            latest_run = run_demand_forecast(db, horizon_days=7)
        rows = (
            db.query(ForecastResult)
            .options(joinedload(ForecastResult.product))
            .filter(ForecastResult.run_id == latest_run.id)
            .order_by(desc(ForecastResult.forecast_units))
            .limit(safe_limit)
            .all()
        )
        return [
            {
                "sku": r.product.sku,
                "name": r.product.name,
                "forecast_7d_units": round(float(r.forecast_units), 1),
                "current_stock": r.product.stock_quantity,
                "data_sufficiency": r.data_sufficiency,
                "low_stock_risk": r.product.stock_quantity < r.forecast_units,
            }
            for r in rows
            if r.product
        ]

    if data_source_id == "return_analytics":
        stats = get_return_analytics(db)
        rows = stats.get("product_return_rates", [])
        return rows[:safe_limit]

    if data_source_id == "reorder_recommendations":
        recs = generate_inventory_recommendations(db)
        positive = [r for r in recs if r["recommended_reorder"] > 0]
        return (positive or recs)[:safe_limit]

    if data_source_id == "pricing_recommendations":
        recs = analyze_product_pricing(db)
        return [
            {
                "sku": r["sku"],
                "name": r["name"],
                "current_price": r["current_price"],
                "recommended_price": round((r["suggested_min_price"] + r["suggested_max_price"]) / 2.0, 2),
                "expected_margin_delta_pct": r["estimated_margin_impact_pct"] or 0.0,
                "action": r["recommended_action"],
            }
            for r in recs[:safe_limit]
        ]

    if data_source_id == "marketing_campaigns":
        camps = (
            db.query(MarketingCampaign)
            .options(joinedload(MarketingCampaign.product))
            .order_by(desc(MarketingCampaign.created_at))
            .limit(safe_limit)
            .all()
        )
        return [
            {
                "id": c.id,
                "title": c.title,
                "channel": c.channel,
                "product_name": c.product.name if c.product else "Storewide",
                "status": c.status,
                "created_at": c.created_at.strftime("%Y-%m-%d"),
            }
            for c in camps
        ]

    raise ValueError(f"Unauthorized data source: {data_source_id}")


def hydrate_dashboard_spec(
    db: Session,
    spec: DashboardSpec,
    override_filters: Optional[DashboardFilters] = None,
) -> Dict[str, Any]:
    active_filters = override_filters or spec.filters
    days = DATE_RANGE_TO_DAYS.get(active_filters.date_range, 30)

    datasets: Dict[str, Any] = {}
    for widget in spec.layout:
        if widget.type == "insight_summary":
            continue
        ds_id = widget.data_source_id
        widget_limit = widget.limit or active_filters.limit or 10
        cache_key = ds_id
        # Fetch once per data_source_id using max requested limit so all widgets sharing a source get enough rows
        if cache_key not in datasets:
            datasets[cache_key] = hydrate_data_source(
                db=db,
                data_source_id=ds_id,
                days=days,
                limit=widget_limit,
                category=active_filters.category,
            )

    updated_spec = spec.model_copy(update={"filters": active_filters})
    return {
        "spec": updated_spec.model_dump(),
        "datasets": datasets,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
