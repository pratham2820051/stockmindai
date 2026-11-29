from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Product
from app.models.commerce import Order, OrderItem
from app.models.intelligence import ForecastResult, ForecastRun, ReturnPrediction
from app.models.phase5 import PriceChangeLog


def _round_price(val: float) -> float:
    return float(Decimal(str(val)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def analyze_product_pricing(
    db: Session, min_margin_pct: float = 25.0, max_discount_pct: float = 20.0
) -> List[Dict[str, Any]]:
    products = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.images))
        .filter(Product.is_active == True)
        .all()
    )

    latest_run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
    fc_map = (
        {
            r.product_id: float(r.forecast_units)
            for r in db.query(ForecastResult).filter(ForecastResult.run_id == latest_run.id).all()
        }
        if latest_run
        else {}
    )

    risk_map = {
        rp.product_id: (float(rp.risk_score), rp.risk_level)
        for rp in db.query(ReturnPrediction).all()
    }

    sales_rows = (
        db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("units"))
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled")
        .group_by(OrderItem.product_id)
        .all()
    )
    sales_map = {r.product_id: int(r.units) for r in sales_rows}

    out: List[Dict[str, Any]] = []
    for p in products:
        price = float(p.price)
        cost = float(p.cost_price)
        has_cost = cost > 0
        gross_margin_pct = round(((price - cost) / price) * 100.0, 1) if (has_cost and price > 0) else None
        velocity = sales_map.get(p.id, 0)
        forecast = fc_map.get(p.id, 0.0)
        risk_score, risk_level = risk_map.get(p.id, (0.2, "low"))

        min_allowed_price = (cost / (1.0 - min_margin_pct / 100.0)) if has_cost else price * (1.0 - max_discount_pct / 100.0)
        floor_price = max(min_allowed_price, price * (1.0 - max_discount_pct / 100.0))

        # Transparent rule-based pricing decision
        if p.stock_quantity <= p.reorder_point and forecast >= p.stock_quantity:
            action = "avoid_discount_low_stock"
            suggested_min = price
            suggested_max = _round_price(price * 1.08)
            explanation = (
                f"Low stock ({p.stock_quantity} units) with strong 7-day forecast ({forecast} units). "
                "Avoid discounting; consider a modest 5–8% price increase to protect margin."
            )
        elif p.stock_quantity > 45 and velocity < 15:
            action = "clearance_promotion"
            suggested_min = _round_price(max(floor_price, price * 0.85))
            suggested_max = _round_price(max(floor_price, price * 0.92))
            explanation = (
                f"Excess stock ({p.stock_quantity} units) with slower historical velocity ({velocity} units). "
                f"Clearance discount within your {min_margin_pct}% margin floor can accelerate turnover."
            )
        elif velocity >= 45 and (gross_margin_pct is None or gross_margin_pct >= min_margin_pct):
            action = "consider_price_increase"
            suggested_min = price
            suggested_max = _round_price(price * 1.06)
            explanation = (
                f"High sales velocity ({velocity} units sold) and healthy demand. "
                "Test a small 4–6% price increase while monitoring conversion."
            )
        elif risk_level == "high":
            action = "maintain_and_fix_returns"
            suggested_min = price
            suggested_max = price
            explanation = (
                "Elevated simulated return risk. Hold current price and prioritize listing/fit improvements "
                "rather than discounting."
            )
        else:
            action = "maintain_current_price"
            suggested_min = _round_price(max(floor_price, price * 0.97))
            suggested_max = _round_price(price * 1.03)
            explanation = "Balanced stock, margin, and demand velocity. Maintain current price."

        if not has_cost:
            explanation += " Note: Unit cost is missing; profit margin could not be computed."

        est_mid = (suggested_min + suggested_max) / 2.0
        est_margin_impact = (
            round((((est_mid - cost) / est_mid) * 100.0) - (gross_margin_pct or 0.0), 1)
            if (has_cost and est_mid > 0 and gross_margin_pct is not None)
            else None
        )

        sorted_imgs = sorted(p.images, key=lambda im: im.sort_order) if p.images else []
        out.append(
            {
                "product_id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category.name if p.category else "",
                "image_url": sorted_imgs[0].url if sorted_imgs else None,
                "current_price": price,
                "cost_price": cost if has_cost else None,
                "gross_margin_pct": gross_margin_pct,
                "sales_velocity": velocity,
                "stock_quantity": p.stock_quantity,
                "forecast_demand": forecast,
                "return_risk_level": risk_level,
                "return_risk_score": risk_score,
                "recommended_action": action,
                "suggested_min_price": suggested_min,
                "suggested_max_price": suggested_max,
                "estimated_margin_impact_pct": est_margin_impact,
                "explanation": explanation,
                "is_estimate": True,
            }
        )

    out.sort(key=lambda x: (-x["sales_velocity"], x["stock_quantity"]))
    return out


def simulate_pricing_scenario(
    cost_price: Optional[float],
    proposed_price: float,
    expected_units: int,
    discount_pct: float = 0.0,
) -> Dict[str, Any]:
    effective_price = round(proposed_price * (1.0 - discount_pct / 100.0), 2)
    scenario_revenue = round(effective_price * expected_units, 2)
    if cost_price is not None and cost_price > 0 and effective_price > 0:
        unit_profit = round(effective_price - cost_price, 2)
        margin_pct = round((unit_profit / effective_price) * 100.0, 1)
        scenario_profit = round(unit_profit * expected_units, 2)
    else:
        unit_profit = None
        margin_pct = None
        scenario_profit = None

    return {
        "effective_price": effective_price,
        "unit_gross_profit": unit_profit,
        "gross_margin_pct": margin_pct,
        "scenario_revenue": scenario_revenue,
        "scenario_gross_profit": scenario_profit,
        "is_estimate": True,
        "note": "Scenario outputs are deterministic estimates based on your assumed unit sales.",
    }


def approve_and_apply_price(
    db: Session,
    product_id: int,
    new_price: float,
    seller_user_id: int,
    reason: str = "",
) -> PriceChangeLog:
    if new_price <= 0:
        raise ValueError("New price must be greater than 0")
    product = db.query(Product).filter(Product.id == product_id).with_for_update().first()
    if not product:
        raise ValueError("Product not found")

    old_price = product.price
    new_dec = Decimal(str(round(new_price, 2)))
    product.price = new_dec

    log = PriceChangeLog(
        product_id=product.id,
        changed_by_user_id=seller_user_id,
        old_price=old_price,
        new_price=new_dec,
        reason=reason or "Seller approved AI pricing recommendation",
    )
    db.add(log)
    db.commit()
    db.refresh(log)
    return log
