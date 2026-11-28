from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_seller
from app.database.session import get_db
from app.models.user import User
from app.services.returns_exchange_service import (
    DEMO_RETURN_WINDOW_DAYS,
    list_customer_returns,
    seller_complete_return_or_exchange,
    seller_decide_return,
    seller_mark_received,
    serialize_return_request,
    submit_customer_return_or_exchange,
)

router = APIRouter(tags=["returns-exchanges"])


class CustomerReturnCreate(BaseModel):
    order_id: int
    product_id: int
    quantity: int = Field(ge=1)
    request_type: str = Field(default="return", pattern="^(return|exchange)$")
    reason: str = Field(min_length=3, max_length=120)
    customer_notes: str = ""
    image_urls: List[str] = []
    replacement_product_id: Optional[int] = None
    replacement_variant_id: Optional[int] = None
    idempotency_key: Optional[str] = None


class SellerDecisionPayload(BaseModel):
    decision: str = Field(pattern="^(approve|reject)$")
    reason: str = ""


class SellerInspectCompletePayload(BaseModel):
    condition: str = Field(pattern="^(good|minor_defect|damaged)$")
    inspection_outcome: str = Field(pattern="^(resellable|refurbish|scrap)$")
    resellable_quantity: int = Field(ge=0)
    complete_mock_refund: bool = True
    dispatch_exchange: bool = True


@router.get("/returns/policy")
def get_return_policy():
    return {
        "return_window_days": DEMO_RETURN_WINDOW_DAYS,
        "eligible_order_status": "delivered",
        "reasons": [
            "Wrong size",
            "Damaged product",
            "Incorrect item",
            "Quality issue",
            "Product not as described",
            "Other",
        ],
        "note": "Demo return & exchange policy. Refunds are simulated (mock_refunded).",
    }


@router.get("/returns/my")
def my_returns(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list_customer_returns(db, user.id)


@router.post("/returns/my")
def create_my_return(
    payload: CustomerReturnCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        req = submit_customer_return_or_exchange(
            db=db,
            user_id=user.id,
            order_id=payload.order_id,
            product_id=payload.product_id,
            quantity=payload.quantity,
            request_type=payload.request_type,
            reason=payload.reason,
            customer_notes=payload.customer_notes,
            image_urls=payload.image_urls,
            replacement_product_id=payload.replacement_product_id,
            replacement_variant_id=payload.replacement_variant_id,
            idempotency_key=payload.idempotency_key,
        )
        return serialize_return_request(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/seller/returns/{return_id}/decision")
def decide_return(
    return_id: int,
    payload: SellerDecisionPayload,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        req = seller_decide_return(db, return_id, payload.decision, payload.reason)
        return serialize_return_request(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/seller/returns/{return_id}/receive")
def receive_return(
    return_id: int,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        req = seller_mark_received(db, return_id)
        return serialize_return_request(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/seller/returns/items/{return_item_id}/resolve")
def resolve_return_item(
    return_item_id: int,
    payload: SellerInspectCompletePayload,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        req = seller_complete_return_or_exchange(
            db=db,
            return_item_id=return_item_id,
            condition=payload.condition,
            inspection_outcome=payload.inspection_outcome,
            resellable_quantity=payload.resellable_quantity,
            complete_mock_refund=payload.complete_mock_refund,
            dispatch_exchange=payload.dispatch_exchange,
        )
        return serialize_return_request(req)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
