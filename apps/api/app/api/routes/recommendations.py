from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_cart_session_id, get_current_user_optional
from app.database.session import get_db
from app.models.user import User
from app.services.recommendation_service import (
    get_cart_recommendations,
    get_home_recommendations,
    get_product_recommendations,
    record_customer_event,
)

router = APIRouter(tags=["recommendations"])


class CustomerEventIn(BaseModel):
    product_id: int
    event_type: str = Field(pattern="^(view|cart_add|purchase)$")


@router.get("/recommendations/home")
def recommendations_home(
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    return get_home_recommendations(db, user.id if user else None, session_id)


@router.get("/recommendations/product/{product_id}")
def recommendations_product(product_id: int, db: Session = Depends(get_db)):
    return get_product_recommendations(db, product_id)


@router.get("/recommendations/cart")
def recommendations_cart(
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    return get_cart_recommendations(db, user.id if user else None, session_id)


@router.post("/customer/events")
def track_customer_event(
    payload: CustomerEventIn,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    record_customer_event(
        db=db,
        product_id=payload.product_id,
        event_type=payload.event_type,
        user_id=user.id if user else None,
        session_id=session_id,
    )
    return {"status": "recorded"}
