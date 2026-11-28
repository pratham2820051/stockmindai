from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_cart_session_id, get_current_user_optional
from app.database.session import get_db
from app.models.catalog import Product, ProductVariant
from app.models.commerce import Cart, CartItem
from app.models.user import User
from app.schemas.commerce import CartItemAdd, CartItemOut, CartItemUpdate, CartOut

router = APIRouter(prefix="/cart", tags=["cart"])


def _get_or_create_cart(db: Session, user: Optional[User], session_id: Optional[str]) -> Cart:
    if user:
        cart = db.query(Cart).filter(Cart.user_id == user.id).first()
        if not cart:
            cart = Cart(user_id=user.id)
            db.add(cart)
            db.commit()
            db.refresh(cart)
        return cart

    if not session_id:
        raise HTTPException(status_code=400, detail="X-Cart-Session header required for guest cart")
    cart = db.query(Cart).filter(Cart.session_id == session_id, Cart.user_id.is_(None)).first()
    if not cart:
        cart = Cart(session_id=session_id)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def _serialize_cart(db: Session, cart: Cart) -> CartOut:
    items = (
        db.query(CartItem)
        .options(
            joinedload(CartItem.product).joinedload(Product.images),
            joinedload(CartItem.variant),
        )
        .filter(CartItem.cart_id == cart.id)
        .order_by(CartItem.id.asc())
        .all()
    )
    out_items: list[CartItemOut] = []
    subtotal = Decimal("0.00")
    count = 0
    for item in items:
        p = item.product
        v = item.variant
        unit_price = p.price + (v.price_delta if v else Decimal("0.00"))
        line_total = unit_price * item.quantity
        avail = v.stock_quantity if v else p.stock_quantity
        img = sorted(p.images, key=lambda i: i.sort_order)[0].url if p.images else ""
        out_items.append(
            CartItemOut(
                id=item.id,
                product_id=p.id,
                variant_id=item.variant_id,
                product_name=p.name,
                product_slug=p.slug,
                sku=v.sku if v else p.sku,
                size=v.size if v else "Free Size",
                unit_price=unit_price,
                quantity=item.quantity,
                line_total=line_total,
                available_stock=avail,
                image_url=img,
            )
        )
        subtotal += line_total
        count += item.quantity

    return CartOut(id=cart.id, items=out_items, item_count=count, subtotal=subtotal)


@router.get("", response_model=CartOut)
def get_cart(
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user, session_id)
    return _serialize_cart(db, cart)


@router.post("/items", response_model=CartOut)
def add_to_cart(
    payload: CartItemAdd,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(Product.id == payload.product_id, Product.is_active == True).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    variant = None
    if payload.variant_id:
        variant = (
            db.query(ProductVariant)
            .filter(ProductVariant.id == payload.variant_id, ProductVariant.product_id == product.id)
            .first()
        )
        if not variant:
            raise HTTPException(status_code=404, detail="Variant not found")

    avail = variant.stock_quantity if variant else product.stock_quantity
    cart = _get_or_create_cart(db, user, session_id)

    existing = (
        db.query(CartItem)
        .filter(
            CartItem.cart_id == cart.id,
            CartItem.product_id == product.id,
            CartItem.variant_id == payload.variant_id,
        )
        .first()
    )
    new_qty = (existing.quantity if existing else 0) + payload.quantity
    if new_qty > avail:
        raise HTTPException(status_code=400, detail=f"Only {avail} units available in stock")

    if existing:
        existing.quantity = new_qty
    else:
        db.add(
            CartItem(
                cart_id=cart.id,
                product_id=product.id,
                variant_id=payload.variant_id,
                quantity=payload.quantity,
            )
        )
    db.commit()
    return _serialize_cart(db, cart)


@router.patch("/items/{item_id}", response_model=CartOut)
def update_cart_item(
    item_id: int,
    payload: CartItemUpdate,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user, session_id)
    item = db.query(CartItem).filter(CartItem.id == item_id, CartItem.cart_id == cart.id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Cart item not found")

    if payload.quantity == 0:
        db.delete(item)
        db.commit()
        return _serialize_cart(db, cart)

    product = db.query(Product).filter(Product.id == item.product_id).first()
    variant = db.query(ProductVariant).filter(ProductVariant.id == item.variant_id).first() if item.variant_id else None
    avail = variant.stock_quantity if variant else product.stock_quantity
    if payload.quantity > avail:
        raise HTTPException(status_code=400, detail=f"Only {avail} units available in stock")

    item.quantity = payload.quantity
    db.commit()
    return _serialize_cart(db, cart)


@router.delete("/items/{item_id}", response_model=CartOut)
def remove_cart_item(
    item_id: int,
    user: Optional[User] = Depends(get_current_user_optional),
    session_id: Optional[str] = Depends(get_cart_session_id),
    db: Session = Depends(get_db),
):
    cart = _get_or_create_cart(db, user, session_id)
    item = db.query(CartItem).filter(CartItem.id == item_id, CartItem.cart_id == cart.id).first()
    if item:
        db.delete(item)
        db.commit()
    return _serialize_cart(db, cart)
