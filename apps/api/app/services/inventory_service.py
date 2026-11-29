import math
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.ml.forecaster import run_demand_forecast
from app.models.catalog import Product
from app.models.commerce import Order, OrderItem
from app.models.intelligence import ForecastResult, ForecastRun, InventoryRecommendation, ReturnItem


def calculate_replenishment(
    forecast_demand: float,
    current_stock: int,
    safety_stock: int,
    inbound_units: int,
    expected_resellable_returns: int,
) -> Dict[str, Any]:
    """
    Time-consistent, return-aware replenishment formula:
    reorder_without_returns = max(0, ceil(forecast_demand + safety_stock - current_stock - inbound_units))
    recommended_reorder     = max(0, ceil(forecast_demand + safety_stock - current_stock - inbound_units - expected_resellable_returns))
    """
    gross_requirement = forecast_demand + safety_stock
    net_without_returns = gross_requirement - current_stock - inbound_units
    reorder_without_returns = max(0, int(math.ceil(net_without_returns)))

    net_with_returns = net_without_returns - expected_resellable_returns
    recommended_reorder = max(0, int(math.ceil(net_with_returns)))

    if current_stock < forecast_demand * 0.5:
        status_flag = "stockout_risk"
    elif recommended_reorder > 0:
        status_flag = "reorder_needed"
    elif current_stock > (forecast_demand + safety_stock) * 2.5 and forecast_demand > 0:
        status_flag = "overstock_risk"
    else:
        status_flag = "healthy"

    return {
        "reorder_without_returns": reorder_without_returns,
        "recommended_reorder": recommended_reorder,
        "units_saved_by_returns": max(0, reorder_without_returns - recommended_reorder),
        "status_flag": status_flag,
    }


def _get_7d_actual_sales_map(db: Session, product_id: Optional[int] = None) -> Dict[int, int]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    q = (
        db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("units"))
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled", Order.created_at >= cutoff)
    )
    if product_id is not None:
        q = q.filter(OrderItem.product_id == product_id)
    rows = q.group_by(OrderItem.product_id).all()
    return {int(r.product_id): int(r.units) for r in rows}


def _get_timely_resellable_returns(db: Session, product_id: int, lead_time_days: int) -> int:
    arrival_cutoff = date.today() + timedelta(days=lead_time_days)
    return int(
        db.query(func.coalesce(func.sum(ReturnItem.resellable_quantity), 0))
        .filter(
            ReturnItem.product_id == product_id,
            ReturnItem.restocked_to_inventory == False,
            ReturnItem.inspection_outcome == "resellable",
            ReturnItem.expected_resale_date <= arrival_cutoff,
        )
        .scalar()
        or 0
    )


def get_product_stock_plan(db: Session, product_id: int) -> Optional[Dict[str, Any]]:
    p = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not p:
        return None

    latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
    f_res = (
        db.query(ForecastResult)
        .filter(ForecastResult.run_id == latest_run.id, ForecastResult.product_id == p.id)
        .first()
        if latest_run
        else None
    )
    forecast_available = f_res is not None
    forecast_demand = float(f_res.forecast_units) if f_res else 0.0
    sufficiency = f_res.data_sufficiency if f_res else "forecast_unavailable"

    actual_sales_7d = _get_7d_actual_sales_map(db, product_id=p.id).get(p.id, 0)
    timely_returns = _get_timely_resellable_returns(db, p.id, p.lead_time_days)

    calc = calculate_replenishment(
        forecast_demand=forecast_demand,
        current_stock=p.stock_quantity,
        safety_stock=p.safety_stock,
        inbound_units=p.inbound_stock,
        expected_resellable_returns=timely_returns,
    )

    sorted_imgs = sorted(p.images, key=lambda im: im.sort_order) if p.images else []
    variants_summary = ", ".join(v.size or v.color or v.sku_suffix for v in (p.variants or [])[:4])

    return {
        "product_id": p.id,
        "name": p.name,
        "sku": p.sku,
        "category": p.category.name if p.category else "",
        "image_url": sorted_imgs[0].url if sorted_imgs else None,
        "variants_summary": variants_summary,
        "actual_sales_7d": actual_sales_7d,
        "current_stock": p.stock_quantity,
        "lead_time_days": p.lead_time_days,
        "safety_stock": p.safety_stock,
        "inbound_units": p.inbound_stock,
        "forecast_available": forecast_available,
        "forecast_demand": forecast_demand if forecast_available else None,
        "forecast_generated_at": latest_run.created_at.isoformat() if latest_run and latest_run.created_at else None,
        "forecast_model": latest_run.model_name if latest_run else None,
        "expected_resellable_returns": timely_returns,
        "reorder_without_returns": calc["reorder_without_returns"],
        "recommended_reorder": calc["recommended_reorder"],
        "units_saved_by_returns": calc["units_saved_by_returns"],
        "status_flag": calc["status_flag"],
        "data_sufficiency": sufficiency,
    }


def generate_inventory_recommendations(db: Session) -> List[Dict[str, Any]]:
    latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
    if not latest_run:
        latest_run = run_demand_forecast(db, horizon_days=7)

    forecast_map = {
        r.product_id: r
        for r in db.query(ForecastResult).filter(ForecastResult.run_id == latest_run.id).all()
    }
    sales_7d_map = _get_7d_actual_sales_map(db)

    products = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
        .filter(Product.is_active == True)
        .all()
    )

    # Clear old recommendations snapshot and generate current recommendations
    db.query(InventoryRecommendation).delete()
    results: List[Dict[str, Any]] = []

    for p in products:
        f_res = forecast_map.get(p.id)
        forecast_available = f_res is not None
        forecast_demand = float(f_res.forecast_units) if f_res else 0.0
        sufficiency = f_res.data_sufficiency if f_res else "limited_history"

        timely_returns = _get_timely_resellable_returns(db, p.id, p.lead_time_days)
        actual_sales_7d = sales_7d_map.get(p.id, 0)

        calc = calculate_replenishment(
            forecast_demand=forecast_demand,
            current_stock=p.stock_quantity,
            safety_stock=p.safety_stock,
            inbound_units=p.inbound_stock,
            expected_resellable_returns=timely_returns,
        )

        explanation = (
            f"7-day forecast: {forecast_demand} units + safety stock {p.safety_stock} "
            f"- current stock {p.stock_quantity} - inbound {p.inbound_stock} "
            f"- timely resellable returns {timely_returns} = {calc['recommended_reorder']} units to reorder "
            f"(saves {calc['units_saved_by_returns']} units vs ignoring returns)."
        )

        rec = InventoryRecommendation(
            product_id=p.id,
            current_stock=p.stock_quantity,
            forecast_demand=forecast_demand,
            safety_stock=p.safety_stock,
            inbound_units=p.inbound_stock,
            expected_resellable_returns=timely_returns,
            reorder_without_returns=calc["reorder_without_returns"],
            recommended_reorder=calc["recommended_reorder"],
            status_flag=calc["status_flag"],
            explanation=explanation,
        )
        db.add(rec)
        sorted_imgs = sorted(p.images, key=lambda im: im.sort_order) if p.images else []
        variants_summary = ", ".join(v.size or v.color or v.sku_suffix for v in (p.variants or [])[:4])
        results.append(
            {
                "product_id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category.name if p.category else "",
                "image_url": sorted_imgs[0].url if sorted_imgs else None,
                "variants_summary": variants_summary,
                "actual_sales_7d": actual_sales_7d,
                "current_stock": p.stock_quantity,
                "lead_time_days": p.lead_time_days,
                "safety_stock": p.safety_stock,
                "inbound_units": p.inbound_stock,
                "forecast_available": forecast_available,
                "forecast_demand": forecast_demand,
                "forecast_generated_at": latest_run.created_at.isoformat() if latest_run and latest_run.created_at else None,
                "forecast_model": latest_run.model_name if latest_run else None,
                "expected_resellable_returns": timely_returns,
                "reorder_without_returns": calc["reorder_without_returns"],
                "recommended_reorder": calc["recommended_reorder"],
                "units_saved_by_returns": calc["units_saved_by_returns"],
                "status_flag": calc["status_flag"],
                "data_sufficiency": sufficiency,
                "explanation": explanation,
            }
        )

    db.commit()
    results.sort(key=lambda x: (-x["recommended_reorder"], x["current_stock"]))
    return results
