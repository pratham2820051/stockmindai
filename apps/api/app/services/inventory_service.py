import math
from datetime import date, timedelta
from typing import Any, Dict, List

from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.ml.forecaster import run_demand_forecast
from app.models.catalog import Product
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


def generate_inventory_recommendations(db: Session) -> List[Dict[str, Any]]:
    latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
    if not latest_run:
        latest_run = run_demand_forecast(db, horizon_days=7)

    forecast_map = {
        r.product_id: r
        for r in db.query(ForecastResult).filter(ForecastResult.run_id == latest_run.id).all()
    }

    products = db.query(Product).options(joinedload(Product.category)).filter(Product.is_active == True).all()
    today = date.today()

    # Clear old recommendations snapshot and generate current recommendations
    db.query(InventoryRecommendation).delete()
    results: List[Dict[str, Any]] = []

    for p in products:
        f_res = forecast_map.get(p.id)
        forecast_demand = float(f_res.forecast_units) if f_res else 0.0
        sufficiency = f_res.data_sufficiency if f_res else "limited_history"

        # Only count resellable returns that are NOT already restocked and arrive within lead_time_days
        arrival_cutoff = today + timedelta(days=p.lead_time_days)
        timely_returns = int(
            db.query(func.coalesce(func.sum(ReturnItem.resellable_quantity), 0))
            .filter(
                ReturnItem.product_id == p.id,
                ReturnItem.restocked_to_inventory == False,
                ReturnItem.inspection_outcome == "resellable",
                ReturnItem.expected_resale_date <= arrival_cutoff,
            )
            .scalar()
            or 0
        )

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
        results.append(
            {
                "product_id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category.name if p.category else "",
                "current_stock": p.stock_quantity,
                "lead_time_days": p.lead_time_days,
                "safety_stock": p.safety_stock,
                "inbound_units": p.inbound_stock,
                "forecast_demand": forecast_demand,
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
