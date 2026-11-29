from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.catalog import Product
from app.models.competitor import CompetitorListing
from app.models.phase5 import PriceChangeLog
from app.models.user import User
from app.services.competitor_extract_service import inspect_competitor_url
from app.services.competitor_search_service import search_google_shopping_candidates
from app.services.competitor_service import (
    classify_competitor_match,
    get_product_competitive_pricing,
    serialize_competitor_listing,
    validate_competitor_url,
)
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


class CompetitorCreateIn(BaseModel):
    marketplace_name: str = Field(min_length=2, max_length=80)
    competitor_product_name: str = Field(min_length=2, max_length=255)
    product_url: str = Field(min_length=8, max_length=1000)
    listed_price: float = Field(gt=0)
    delivery_fee: float = Field(ge=0, default=0.0)
    currency: str = Field(default="INR", min_length=3, max_length=8)
    brand: str = Field(default="", max_length=120)
    specifications: str = Field(default="", max_length=1000)
    size_or_variant: str = Field(default="", max_length=80)
    image_url: Optional[str] = Field(default=None, max_length=1000)
    source_type: Literal["manual", "url_metadata", "authorized_api", "licensed_provider"] = "manual"
    match_classification: Optional[
        Literal["exact_match", "close_alternative", "broadly_similar", "not_comparable"]
    ] = None
    match_status: Literal["proposed", "confirmed", "rejected"] = "proposed"
    match_reason: Optional[str] = Field(default=None, max_length=400)


class CompetitorInspectUrlIn(BaseModel):
    product_url: str = Field(min_length=8, max_length=1000)


class CompetitorUpdateIn(BaseModel):
    listed_price: Optional[float] = Field(default=None, gt=0)
    delivery_fee: Optional[float] = Field(default=None, ge=0)
    product_url: Optional[str] = Field(default=None, min_length=8, max_length=1000)
    specifications: Optional[str] = Field(default=None, max_length=1000)
    size_or_variant: Optional[str] = Field(default=None, max_length=80)


class CompetitorMatchReviewIn(BaseModel):
    match_status: Literal["confirmed", "rejected", "proposed"]
    match_classification: Optional[
        Literal["exact_match", "close_alternative", "broadly_similar", "not_comparable"]
    ] = None


@router.post("/products/{product_id}/competitors/inspect-url")
async def inspect_product_competitor_url(
    product_id: int,
    payload: CompetitorInspectUrlIn,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    try:
        res = await inspect_competitor_url(payload.product_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if res.get("status") == "ok" and res.get("title"):
        match_cls, match_reason = await classify_competitor_match(
            product=product,
            competitor_name=res["title"],
            brand=res.get("brand", ""),
            specifications=res.get("specifications", ""),
            size_or_variant="",
        )
        res["match_classification"] = match_cls
        res["match_reason"] = match_reason
    return res


@router.get("/products/{product_id}/competitors/search")
async def search_product_competitors(
    product_id: int,
    refresh: bool = Query(default=False),
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        return await search_google_shopping_candidates(db, product_id=product_id, refresh=refresh)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/products/{product_id}/competitors")
def list_product_competitors(
    product_id: int,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    data = get_product_competitive_pricing(db, product_id)
    if not data:
        raise HTTPException(status_code=404, detail="Product not found")
    return data


@router.post("/products/{product_id}/competitors", status_code=201)
async def add_product_competitor(
    product_id: int,
    payload: CompetitorCreateIn,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    try:
        safe_url = validate_competitor_url(payload.product_url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if payload.match_classification and payload.match_reason:
        match_cls, match_reason = payload.match_classification, payload.match_reason
    else:
        match_cls, match_reason = await classify_competitor_match(
            product=product,
            competitor_name=payload.competitor_product_name,
            brand=payload.brand,
            specifications=payload.specifications,
            size_or_variant=payload.size_or_variant,
        )
    eff_price = round(payload.listed_price + payload.delivery_fee, 2)
    ver_status = (
        "api_verified"
        if payload.source_type in ("authorized_api", "licensed_provider")
        else ("metadata_extracted" if payload.source_type == "url_metadata" else "seller_entered")
    )
    safe_img = ""
    if payload.image_url:
        try:
            safe_img = validate_competitor_url(payload.image_url)
        except ValueError:
            safe_img = ""

    # Avoid unnecessary duplicate records for the same product & URL
    existing = (
        db.query(CompetitorListing)
        .filter(
            CompetitorListing.product_id == product.id,
            CompetitorListing.user_id == seller.id,
            CompetitorListing.product_url == safe_url,
        )
        .first()
    )
    if existing:
        existing.marketplace_name = payload.marketplace_name.strip()
        existing.competitor_product_name = payload.competitor_product_name.strip()
        existing.brand = payload.brand.strip()
        existing.specifications = payload.specifications.strip()
        existing.size_or_variant = payload.size_or_variant.strip()
        if safe_img:
            existing.image_url = safe_img
        existing.listed_price = Decimal(str(round(payload.listed_price, 2)))
        existing.delivery_fee = Decimal(str(round(payload.delivery_fee, 2)))
        existing.effective_price = Decimal(str(eff_price))
        existing.match_classification = match_cls
        existing.match_status = payload.match_status
        existing.match_reason = match_reason
        existing.source_type = payload.source_type
        existing.verification_status = ver_status
        existing.last_verified_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(existing)
        return serialize_competitor_listing(existing)

    row = CompetitorListing(
        product_id=product.id,
        user_id=seller.id,
        marketplace_name=payload.marketplace_name.strip(),
        competitor_product_name=payload.competitor_product_name.strip(),
        product_url=safe_url,
        listed_price=Decimal(str(round(payload.listed_price, 2))),
        delivery_fee=Decimal(str(round(payload.delivery_fee, 2))),
        effective_price=Decimal(str(eff_price)),
        currency=payload.currency.strip().upper(),
        brand=payload.brand.strip(),
        specifications=payload.specifications.strip(),
        size_or_variant=payload.size_or_variant.strip(),
        image_url=safe_img,
        source_type=payload.source_type,
        verification_status=ver_status,
        match_classification=match_cls,
        match_status=payload.match_status,
        match_reason=match_reason,
        last_verified_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return serialize_competitor_listing(row)


@router.patch("/competitors/{listing_id}")
def update_competitor_listing(
    listing_id: int,
    payload: CompetitorUpdateIn,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(CompetitorListing)
        .filter(CompetitorListing.id == listing_id, CompetitorListing.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Competitor listing not found")

    if payload.product_url is not None:
        try:
            row.product_url = validate_competitor_url(payload.product_url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc))
    if payload.listed_price is not None:
        row.listed_price = Decimal(str(round(payload.listed_price, 2)))
    if payload.delivery_fee is not None:
        row.delivery_fee = Decimal(str(round(payload.delivery_fee, 2)))
    if payload.specifications is not None:
        row.specifications = payload.specifications.strip()
    if payload.size_or_variant is not None:
        row.size_or_variant = payload.size_or_variant.strip()

    row.effective_price = row.listed_price + row.delivery_fee
    row.last_verified_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return serialize_competitor_listing(row)


@router.patch("/competitors/{listing_id}/match")
def review_competitor_match(
    listing_id: int,
    payload: CompetitorMatchReviewIn,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(CompetitorListing)
        .filter(CompetitorListing.id == listing_id, CompetitorListing.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Competitor listing not found")

    row.match_status = payload.match_status
    if payload.match_classification is not None:
        row.match_classification = payload.match_classification
    db.commit()
    db.refresh(row)
    return serialize_competitor_listing(row)


@router.delete("/competitors/{listing_id}")
def delete_competitor_listing(
    listing_id: int,
    seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    row = (
        db.query(CompetitorListing)
        .filter(CompetitorListing.id == listing_id, CompetitorListing.user_id == seller.id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Competitor listing not found")
    db.delete(row)
    db.commit()
    return {"deleted": True, "id": listing_id}
