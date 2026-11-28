from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.phase5 import PriceChangeLog
from app.models.user import User
from app.services.pricing_service import (
    analyze_product_pricing,
    approve_and_apply_price,
    simulate_pricing_scenario,
)

router = APIRouter(prefix="/seller/pricing", tags=["seller-pricing"])


class PricingSimulateIn(BaseModel):
    cost_price: Optional[float] = Field(default=None, ge=0)
    proposed_price: float = Field(gt=0)
    expected_units: int = Field(ge=1, default=30)
    discount_pct: float = Field(ge=0, le=80, default=0.0)


class PricingApproveIn(BaseModel):
    product_id: int
    new_price: float = Field(gt=0)
    reason: str = ""


@router.get("/overview")
def pricing_overview(
    min_margin_pct: float = Query(default=25.0, ge=0, le=90),
    max_discount_pct: float = Query(default=20.0, ge=0, le=70),
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    items = analyze_product_pricing(db, min_margin_pct=min_margin_pct, max_discount_pct=max_discount_pct)
    return {
        "items": items,
        "limitations_note": "Recommendations use internal cost, stock, velocity, and forecasts. External competitor prices are not fabricated.",
    }


@router.post("/simulate")
def pricing_simulate(payload: PricingSimulateIn, _seller: User = Depends(require_seller)):
    return simulate_pricing_scenario(
        cost_price=payload.cost_price,
        proposed_price=payload.proposed_price,
        expected_units=payload.expected_units,
        discount_pct=payload.discount_pct,
    )


@router.post("/approve")
def pricing_approve(
    payload: PricingApproveIn,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        log = approve_and_apply_price(
            db=db,
            product_id=payload.product_id,
            new_price=payload.new_price,
            seller_user_id=seller.id,
            reason=payload.reason,
        )
        return {
            "log_id": log.id,
            "product_id": log.product_id,
            "old_price": float(log.old_price),
            "new_price": float(log.new_price),
            "reason": log.reason,
            "created_at": log.created_at.isoformat(),
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/history")
def pricing_history(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    logs = (
        db.query(PriceChangeLog)
        .options(joinedload(PriceChangeLog.product))
        .order_by(desc(PriceChangeLog.created_at))
        .limit(30)
        .all()
    )
    return [
        {
            "id": l.id,
            "product_id": l.product_id,
            "product_name": l.product.name if l.product else "",
            "sku": l.product.sku if l.product else "",
            "old_price": float(l.old_price),
            "new_price": float(l.new_price),
            "reason": l.reason,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]
