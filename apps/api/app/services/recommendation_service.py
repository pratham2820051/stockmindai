from collections import Counter
from typing import Any, Dict, List, Optional
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Category, Product
from app.models.commerce import Cart, CartItem, Order, OrderItem
from app.models.phase5 import CustomerEvent


FALLBACK_IMG = "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=80"


def _serialize_rec(p: Product, reason: str, score: float = 1.0) -> Dict[str, Any]:
    img = sorted(p.images, key=lambda i: i.sort_order)[0].url if p.images else FALLBACK_IMG
    return {
        "id": p.id,
        "name": p.name,
        "slug": p.slug,
        "sku": p.sku,
        "category_id": p.category_id,
        "category_name": p.category.name if p.category else "",
        "category_slug": p.category.slug if p.category else "",
        "price": float(p.price),
        "compare_at_price": float(p.compare_at_price) if p.compare_at_price else None,
        "stock_quantity": p.stock_quantity,
        "image_url": img,
        "default_variant_id": p.variants[0].id if p.variants else None,
        "reason": reason,
        "score": round(score, 3),
    }


def _active_in_stock_products(db: Session) -> List[Product]:
    return (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
        .filter(Product.is_active == True, Product.stock_quantity > 0)
        .all()
    )


def _popularity_map(db: Session) -> Dict[int, int]:
    rows = (
        db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("units"))
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled")
        .group_by(OrderItem.product_id)
        .all()
    )
    return {r.product_id: int(r.units) for r in rows}


def _copurchase_scores(db: Session, seed_product_ids: List[int]) -> Counter:
    if not seed_product_ids:
        return Counter()
    order_ids = [
        r[0]
        for r in db.query(OrderItem.order_id)
        .filter(OrderItem.product_id.in_(seed_product_ids))
        .distinct()
        .limit(200)
        .all()
    ]
    if not order_ids:
        return Counter()
    co_rows = (
        db.query(OrderItem.product_id, func.count(OrderItem.id).label("cnt"))
        .filter(OrderItem.order_id.in_(order_ids), ~OrderItem.product_id.in_(seed_product_ids))
        .group_by(OrderItem.product_id)
        .all()
    )
    counts = Counter()
    for r in co_rows:
        counts[r.product_id] = int(r.cnt)
    return counts


def record_customer_event(
    db: Session,
    product_id: int,
    event_type: str,
    user_id: Optional[int],
    session_id: Optional[str],
) -> None:
    if not user_id and not session_id:
        return
    prod = db.query(Product).filter(Product.id == product_id, Product.is_active == True).first()
    if not prod:
        return
    db.add(
        CustomerEvent(
            user_id=user_id,
            session_id=session_id,
            product_id=product_id,
            event_type=event_type,
        )
    )
    db.commit()


def get_home_recommendations(
    db: Session, user_id: Optional[int], session_id: Optional[str]
) -> Dict[str, List[Dict[str, Any]]]:
    products = _active_in_stock_products(db)
    prod_map = {p.id: p for p in products}
    pop = _popularity_map(db)

    # Trending sorted by sales popularity
    trending_sorted = sorted(products, key=lambda p: (-pop.get(p.id, 0), -int(p.is_featured), p.id))
    trending = [_serialize_rec(p, "Trending best-seller across the store", pop.get(p.id, 0)) for p in trending_sorted[:4]]

    # Customer's own recent events (never another user's)
    recent_ids: List[int] = []
    if user_id:
        ev_rows = (
            db.query(CustomerEvent.product_id)
            .filter(CustomerEvent.user_id == user_id)
            .order_by(desc(CustomerEvent.created_at))
            .limit(20)
            .all()
        )
        recent_ids = list(dict.fromkeys(r[0] for r in ev_rows if r[0] in prod_map))
    elif session_id:
        ev_rows = (
            db.query(CustomerEvent.product_id)
            .filter(CustomerEvent.session_id == session_id, CustomerEvent.user_id.is_(None))
            .order_by(desc(CustomerEvent.created_at))
            .limit(20)
            .all()
        )
        recent_ids = list(dict.fromkeys(r[0] for r in ev_rows if r[0] in prod_map))

    # Customer's own purchase history
    purchased_ids: List[int] = []
    if user_id:
        p_rows = (
            db.query(OrderItem.product_id)
            .join(Order, OrderItem.order_id == Order.id)
            .filter(Order.user_id == user_id, Order.status != "cancelled")
            .order_by(desc(Order.created_at))
            .limit(20)
            .all()
        )
        purchased_ids = list(dict.fromkeys(r[0] for r in p_rows if r[0] in prod_map))

    recently_viewed = [
        _serialize_rec(prod_map[pid], "Recently viewed by you", 1.0)
        for pid in recent_ids[:4]
    ]

    # Preferred categories from user's own history
    affinity_cats = Counter()
    for pid in recent_ids + purchased_ids:
        if pid in prod_map:
            affinity_cats[prod_map[pid].category_id] += 1

    if affinity_cats:
        top_cat_id = affinity_cats.most_common(1)[0][0]
        cat_candidates = [p for p in trending_sorted if p.category_id == top_cat_id and p.id not in purchased_ids[:2]]
        popular_in_category = [
            _serialize_rec(p, f"Popular in {p.category.name}", pop.get(p.id, 0))
            for p in cat_candidates[:4]
        ]
        rec_candidates = [
            p for p in trending_sorted if p.id not in recent_ids[:2]
        ]
        rec_scored = sorted(
            rec_candidates,
            key=lambda p: (-(affinity_cats.get(p.category_id, 0) * 10 + pop.get(p.id, 0)), p.id),
        )
        recommended_for_you = [
            _serialize_rec(
                p,
                f"Matched to your interest in {p.category.name}" if affinity_cats.get(p.category_id, 0) > 0 else "Popular pick for you",
                pop.get(p.id, 0),
            )
            for p in rec_scored[:4]
        ]
    else:
        popular_in_category = [
            _serialize_rec(p, f"Popular in {p.category.name}", pop.get(p.id, 0))
            for p in trending_sorted[4:8]
        ]
        recommended_for_you = [
            _serialize_rec(p, "Popular pick for new shoppers", pop.get(p.id, 0))
            for p in trending_sorted[:4]
        ]

    seed_ids = (purchased_ids or recent_ids)[:3] or [p.id for p in trending_sorted[:2]]
    co_counts = _copurchase_scores(db, seed_ids)
    co_sorted = sorted(
        [p for p in products if p.id not in seed_ids],
        key=lambda p: (-co_counts.get(p.id, 0), -pop.get(p.id, 0)),
    )
    frequently_bought_together = [
        _serialize_rec(
            p,
            "Frequently bought together in customer orders" if co_counts.get(p.id, 0) > 0 else "Popular pairing",
            co_counts.get(p.id, 0),
        )
        for p in co_sorted[:4]
    ]

    return {
        "recommended_for_you": recommended_for_you,
        "trending": trending,
        "popular_in_category": popular_in_category,
        "recently_viewed": recently_viewed,
        "frequently_bought_together": frequently_bought_together,
    }


def get_product_recommendations(db: Session, product_id: int) -> Dict[str, List[Dict[str, Any]]]:
    target = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )
    if not target:
        return {"similar_products": [], "complete_the_look": [], "customers_also_bought": []}

    products = [p for p in _active_in_stock_products(db) if p.id != product_id]
    pop = _popularity_map(db)

    # Similar Products: same category & close price band
    same_cat = [p for p in products if p.category_id == target.category_id]
    same_cat.sort(key=lambda p: (abs(float(p.price) - float(target.price)), -pop.get(p.id, 0)))
    similar_products = [
        _serialize_rec(p, f"Similar style in {target.category.name if target.category else 'same category'}", pop.get(p.id, 0))
        for p in same_cat[:4]
    ]

    # Complete the Look: complementary categories (e.g. Footwear / Bags & Accessories / Bottoms)
    comp_cats = [p for p in products if p.category_id != target.category_id]
    comp_cats.sort(key=lambda p: (-pop.get(p.id, 0), abs(float(p.price) - float(target.price) * 0.8)))
    complete_the_look = [
        _serialize_rec(p, f"Pairs well from {p.category.name}", pop.get(p.id, 0))
        for p in comp_cats[:4]
    ]

    # Customers Also Bought: co-purchase counts
    co_counts = _copurchase_scores(db, [product_id])
    also_sorted = sorted(products, key=lambda p: (-co_counts.get(p.id, 0), -pop.get(p.id, 0)))
    customers_also_bought = [
        _serialize_rec(
            p,
            f"Bought together in {co_counts[p.id]} orders" if co_counts.get(p.id, 0) > 0 else "Popular with shoppers",
            co_counts.get(p.id, 0),
        )
        for p in also_sorted[:4]
    ]

    return {
        "similar_products": similar_products,
        "complete_the_look": complete_the_look,
        "customers_also_bought": customers_also_bought,
    }


def get_cart_recommendations(
    db: Session, user_id: Optional[int], session_id: Optional[str]
) -> Dict[str, List[Dict[str, Any]]]:
    cart: Optional[Cart] = None
    if user_id:
        cart = db.query(Cart).filter(Cart.user_id == user_id).first()
    elif session_id:
        cart = db.query(Cart).filter(Cart.session_id == session_id, Cart.user_id.is_(None)).first()

    cart_pids = [ci.product_id for ci in db.query(CartItem).filter(CartItem.cart_id == cart.id).all()] if cart else []
    products = [p for p in _active_in_stock_products(db) if p.id not in cart_pids]
    pop = _popularity_map(db)

    co_counts = _copurchase_scores(db, cart_pids)
    co_sorted = sorted(products, key=lambda p: (-co_counts.get(p.id, 0), -pop.get(p.id, 0)))
    frequently_bought_together = [
        _serialize_rec(
            p,
            "Frequently bought with items in your cart" if co_counts.get(p.id, 0) > 0 else "Top store pairing",
            co_counts.get(p.id, 0),
        )
        for p in co_sorted[:4]
    ]

    # Suggested Add-ons: affordable accessories / items under ₹1,500
    addons = sorted(
        [p for p in products if float(p.price) <= 1500],
        key=lambda p: (-pop.get(p.id, 0), float(p.price)),
    )
    suggested_addons = [
        _serialize_rec(p, "Easy add-on under ₹1,500", pop.get(p.id, 0))
        for p in addons[:4]
    ]

    return {
        "suggested_addons": suggested_addons,
        "frequently_bought_together": frequently_bought_together,
    }
