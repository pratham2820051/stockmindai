import uuid
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_cart_session_id, get_current_user, get_current_user_optional, require_seller
from app.database.session import get_db
from app.models.catalog import Product, ProductVariant
from app.models.commerce import Cart, CartItem, InventoryMovement, Order, OrderItem, Payment
from app.models.user import User
from app.schemas.commerce import CheckoutRequest, OrderOut, OrderStatusUpdate

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post("/checkout", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def checkout(
    payload: CheckoutRequest,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    # 1. Prevent duplicate submissions via idempotency key
    if payload.idempotency_key:
        existing_order = (
            db.query(Order)
            .options(joinedload(Order.items))
            .filter(Order.idempotency_key == payload.idempotency_key)
            .first()
        )
        if existing_order:
            return existing_order

    # 2. Resolve items from payload or persisted cart
    cart: Optional[Cart] = None
    if user:
        cart = db.query(Cart).filter(Cart.user_id == user.id).first()
    elif session_id:
        cart = db.query(Cart).filter(Cart.session_id == session_id, Cart.user_id.is_(None)).first()

    requested_items: list[tuple[int, Optional[int], int]] = []
    if payload.items and len(payload.items) > 0:
        for it in payload.items:
            requested_items.append((it.product_id, it.variant_id, it.quantity))
    elif cart:
        cart_items = db.query(CartItem).filter(CartItem.cart_id == cart.id).all()
        for ci in cart_items:
            requested_items.append((ci.product_id, ci.variant_id, ci.quantity))

    if not requested_items:
        raise HTTPException(status_code=400, detail="Your cart is empty")

    # 3. Lock product rows in deterministic order to prevent concurrent overselling & deadlocks
    product_ids = sorted({pid for pid, _, _ in requested_items})
    locked_products = {
        p.id: p
        for p in db.query(Product).filter(Product.id.in_(product_ids)).with_for_update().all()
    }

    variant_ids = sorted({vid for _, vid, _ in requested_items if vid is not None})
    locked_variants = (
        {
            v.id: v
            for v in db.query(ProductVariant).filter(ProductVariant.id.in_(variant_ids)).with_for_update().all()
        }
        if variant_ids
        else {}
    )

    subtotal = Decimal("0.00")
    order_items_to_create: list[OrderItem] = []
    movements_to_create: list[InventoryMovement] = []

    for pid, vid, qty in requested_items:
        product = locked_products.get(pid)
        if not product or not product.is_active:
            raise HTTPException(status_code=404, detail=f"Product {pid} is unavailable")

        variant = locked_variants.get(vid) if vid else None
        if vid and (not variant or variant.product_id != product.id):
            raise HTTPException(status_code=404, detail=f"Variant {vid} not found")

        available = variant.stock_quantity if variant else product.stock_quantity
        if qty > available:
            raise HTTPException(
                status_code=409,
                detail=f"Insufficient stock for {product.name}. Requested {qty}, available {available}.",
            )

        # Deduct stock atomically
        if variant:
            variant.stock_quantity -= qty
        product.stock_quantity -= qty

        unit_price = product.price + (variant.price_delta if variant else Decimal("0.00"))
        line_total = unit_price * qty
        subtotal += line_total

        order_items_to_create.append(
            OrderItem(
                product_id=product.id,
                variant_id=variant.id if variant else None,
                product_name=product.name,
                sku=variant.sku if variant else product.sku,
                size=variant.size if variant else "Free Size",
                unit_price=unit_price,
                quantity=qty,
                line_total=line_total,
            )
        )
        movements_to_create.append(
            InventoryMovement(
                product_id=product.id,
                variant_id=variant.id if variant else None,
                movement_type="sale",
                quantity_delta=-qty,
                reference_type="order",
                note=f"Order checkout ({qty} units)",
            )
        )

    shipping_fee = Decimal("0.00") if subtotal >= Decimal("999.00") else Decimal("79.00")
    total_amount = subtotal + shipping_fee
    order_number = f"SM-{uuid.uuid4().hex[:8].upper()}"

    order = Order(
        order_number=order_number,
        user_id=user.id if user else None,
        idempotency_key=payload.idempotency_key,
        customer_name=payload.customer_name.strip(),
        customer_email=payload.customer_email.lower(),
        customer_phone=payload.customer_phone.strip(),
        shipping_address=payload.shipping_address.strip(),
        status="placed",
        payment_status="paid" if payload.payment_method == "demo_upi" else "cod_pending",
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        total_amount=total_amount,
        is_demo_data=False,
    )
    db.add(order)
    db.flush()

    for oi in order_items_to_create:
        oi.order_id = order.id
        db.add(oi)

    for mv in movements_to_create:
        mv.reference_id = order.order_number
        db.add(mv)

    db.add(
        Payment(
            order_id=order.id,
            method=payload.payment_method,
            status="completed" if payload.payment_method == "demo_upi" else "pending",
            amount=total_amount,
            reference=f"DEMO-{order.order_number}",
        )
    )

    if cart:
        db.query(CartItem).filter(CartItem.cart_id == cart.id).delete()

    db.commit()
    return db.query(Order).options(joinedload(Order.items)).filter(Order.id == order.id).first()


@router.get("/my", response_model=list[OrderOut])
def my_orders(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.user_id == user.id)
        .order_by(desc(Order.created_at))
        .all()
    )


@router.get("/my/{order_id}", response_model=OrderOut)
def my_order_detail(order_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    order = (
        db.query(Order)
        .options(joinedload(Order.items))
        .filter(Order.id == order_id, Order.user_id == user.id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.get("/public/{order_id}", response_model=OrderOut)
def get_order_confirmation(order_id: int, db: Session = Depends(get_db)):
    order = db.query(Order).options(joinedload(Order.items)).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order


@router.get("/seller", response_model=list[OrderOut])
def seller_list_orders(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=500),
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    q = db.query(Order).options(
        joinedload(Order.items).joinedload(OrderItem.product).joinedload(Product.images)
    )
    if status_filter:
        q = q.filter(Order.status == status_filter)
    return q.order_by(desc(Order.created_at)).limit(limit).all()


@router.patch("/seller/{order_id}/status", response_model=OrderOut)
def seller_update_order_status(
    order_id: int,
    payload: OrderStatusUpdate,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    order = db.query(Order).options(joinedload(Order.items)).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    # Safe status transition: never deduct stock twice; only restock if transitioning into cancelled from non-cancelled
    if payload.status == "cancelled" and order.status != "cancelled":
        for item in order.items:
            product = db.query(Product).filter(Product.id == item.product_id).with_for_update().first()
            if product:
                product.stock_quantity += item.quantity
                db.add(
                    InventoryMovement(
                        product_id=product.id,
                        variant_id=item.variant_id,
                        movement_type="adjustment",
                        quantity_delta=item.quantity,
                        reference_type="order_cancel",
                        reference_id=order.order_number,
                        note="Restocked from cancelled order",
                    )
                )

    order.status = payload.status
    if payload.payment_status:
        order.payment_status = payload.payment_status
    db.commit()
    db.refresh(order)
    return order
