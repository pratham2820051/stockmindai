import random
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from app.core.security import hash_password
from app.database.session import Base, SessionLocal, engine
from app.ml.forecaster import run_demand_forecast
from app.models.catalog import Category, Product, ProductImage, ProductVariant
from app.models.commerce import InventoryMovement, Order, OrderItem, Payment
from app.models.intelligence import ReturnItem, ReturnRequest
from app.models.user import Role, User
from app.services.inventory_service import generate_inventory_recommendations
from app.services.returns_service import train_and_predict_return_risk


CATEGORIES = [
    ("Kurtas & Ethnic", "kurtas-ethnic", "Handloom cotton kurtas, festive sets, and breathable ethnicwear."),
    ("Sarees & Drapes", "sarees-drapes", "Linen, mulberry silk-blend, and everyday artisanal sarees."),
    ("Casual Shirts", "casual-shirts", "Linen-cotton shirts and relaxed resort silhouettes."),
    ("Denim & Trousers", "denim-trousers", "Tailored chinos, relaxed denim, and everyday bottoms."),
    ("Footwear", "footwear", "Handcrafted Kolhapuri flats, loafers, and cushioned mules."),
    ("Bags & Accessories", "bags-accessories", "Canvas totes, leatherette slings, and woven stoles."),
]

# 36 realistic Indian D2C fashion & lifestyle products (prices in INR)
PRODUCTS = [
    # Kurtas & Ethnic (6)
    ("Jaipur Indigo Block-Print Kurta", "SM-ETH-1001", "kurtas-ethnic", 1499, 1999, 45, 15, 7, 10, True, "https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=800&q=80"),
    ("Chanderi Cotton Festive Kurta Set", "SM-ETH-1002", "kurtas-ethnic", 2499, 2999, 22, 18, 7, 8, True, "https://images.unsplash.com/photo-1610030469983-98e550d6193c?auto=format&fit=crop&w=800&q=80"),
    ("Ivory Chikankari Straight Kurta", "SM-ETH-1003", "kurtas-ethnic", 1899, 2299, 14, 20, 7, 10, True, "https://images.unsplash.com/photo-1594633312681-425c7b97ccd1?auto=format&fit=crop&w=800&q=80"),
    ("Terracotta Khadi Mandarin Tunic", "SM-ETH-1004", "kurtas-ethnic", 1299, 1599, 64, 12, 7, 6, False, "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?auto=format&fit=crop&w=800&q=80"),
    ("Mustard Bandhani Anarkali Dress", "SM-ETH-1005", "kurtas-ethnic", 2799, 3499, 11, 15, 7, 8, False, "https://images.unsplash.com/photo-1539008835657-9e8e9680c956?auto=format&fit=crop&w=800&q=80"),
    ("Sage Modal Everyday Kurta", "SM-ETH-1006", "kurtas-ethnic", 1199, 1499, 52, 15, 5, 8, False, "https://images.unsplash.com/photo-1485968579580-b6d095142e6e?auto=format&fit=crop&w=800&q=80"),

    # Sarees & Drapes (6)
    ("Kanchipuram Soft Silk-Blend Saree", "SM-SAR-2001", "sarees-drapes", 3999, 4999, 18, 12, 10, 6, True, "https://images.unsplash.com/photo-1617627143750-d86bc21e42bb?auto=format&fit=crop&w=800&q=80"),
    ("Bengal Handloom Linen Saree", "SM-SAR-2002", "sarees-drapes", 2699, 3299, 31, 12, 7, 8, True, "https://images.unsplash.com/photo-1595777457583-95e059d581b8?auto=format&fit=crop&w=800&q=80"),
    ("Maheshwari Zari Border Saree", "SM-SAR-2003", "sarees-drapes", 3299, 3999, 9, 14, 7, 6, False, "https://images.unsplash.com/photo-1617627143750-d86bc21e42bb?auto=format&fit=crop&w=800&q=80"),
    ("Pastel Organza Floral Drape", "SM-SAR-2004", "sarees-drapes", 2899, 3599, 26, 12, 7, 5, False, "https://images.unsplash.com/photo-1595777457583-95e059d581b8?auto=format&fit=crop&w=800&q=80"),
    ("Charcoal Mulmul Cotton Saree", "SM-SAR-2005", "sarees-drapes", 1799, 2199, 58, 12, 5, 5, False, "https://images.unsplash.com/photo-1572804013309-59a88b7e92f1?auto=format&fit=crop&w=800&q=80"),
    ("Rosewood Kalamkari Printed Saree", "SM-SAR-2006", "sarees-drapes", 2199, 2699, 41, 12, 7, 6, False, "https://images.unsplash.com/photo-1551488831-00ddcb6c6bd3?auto=format&fit=crop&w=800&q=80"),

    # Casual Shirts (6)
    ("Kochi Breezy Linen Resort Shirt", "SM-SHT-3001", "casual-shirts", 1399, 1799, 36, 18, 7, 10, True, "https://images.unsplash.com/photo-1596755094514-f87e34085b2c?auto=format&fit=crop&w=800&q=80"),
    ("Indigo Chambray Workwear Shirt", "SM-SHT-3002", "casual-shirts", 1599, 1999, 16, 20, 7, 10, True, "https://images.unsplash.com/photo-1602810318383-e386cc2a3ccf?auto=format&fit=crop&w=800&q=80"),
    ("Oatmeal Oxford Button-Down", "SM-SHT-3003", "casual-shirts", 1499, 1899, 44, 15, 7, 8, False, "https://images.unsplash.com/photo-1620012253295-c15cc3e65df4?auto=format&fit=crop&w=800&q=80"),
    ("Olive Slub Cotton Overshirt", "SM-SHT-3004", "casual-shirts", 1899, 2399, 19, 15, 7, 8, False, "https://images.unsplash.com/photo-1598033129183-c4f50c736f10?auto=format&fit=crop&w=800&q=80"),
    ("Navy Micro-Check Poplin Shirt", "SM-SHT-3005", "casual-shirts", 1299, 1699, 72, 12, 5, 6, False, "https://images.unsplash.com/photo-1589310243389-96a5483213a8?auto=format&fit=crop&w=800&q=80"),
    ("Sandstone Waffle Knit Polo", "SM-SHT-3006", "casual-shirts", 1199, 1499, 33, 15, 7, 8, False, "https://images.unsplash.com/photo-1586363104862-3a5e2ab60d99?auto=format&fit=crop&w=800&q=80"),

    # Denim & Trousers (6)
    ("Relaxed Tapered Selvedge Denim", "SM-DNM-4001", "denim-trousers", 2299, 2799, 28, 18, 7, 10, True, "https://images.unsplash.com/photo-1542272604-787c3835535d?auto=format&fit=crop&w=800&q=80"),
    ("Beige Stretch Pleated Chinos", "SM-DNM-4002", "denim-trousers", 1799, 2199, 12, 18, 7, 10, True, "https://images.unsplash.com/photo-1473966968600-fa801b869a1a?auto=format&fit=crop&w=800&q=80"),
    ("Charcoal Linen Drawstring Pants", "SM-DNM-4003", "denim-trousers", 1599, 1999, 39, 15, 7, 8, False, "https://images.unsplash.com/photo-1594633313593-bab3825d0caf?auto=format&fit=crop&w=800&q=80"),
    ("High-Rise Wide-Leg Ecru Jeans", "SM-DNM-4004", "denim-trousers", 2199, 2699, 17, 16, 7, 8, False, "https://images.unsplash.com/photo-1541099649105-f69ad21f3246?auto=format&fit=crop&w=800&q=80"),
    ("Espresso Cargo Utility Trousers", "SM-DNM-4005", "denim-trousers", 1999, 2499, 55, 14, 7, 6, False, "https://images.unsplash.com/photo-1624378439575-d8705ad7ae80?auto=format&fit=crop&w=800&q=80"),
    ("Midnight Slim-Fit Stretch Jeans", "SM-DNM-4006", "denim-trousers", 2099, 2599, 24, 15, 7, 8, False, "https://images.unsplash.com/photo-1582552938357-32b906df40cb?auto=format&fit=crop&w=800&q=80"),

    # Footwear (6)
    ("Handcrafted Tan Kolhapuri Flats", "SM-FTW-5001", "footwear", 1299, 1699, 34, 15, 7, 8, True, "https://images.unsplash.com/photo-1543163521-1bf539c55dd2?auto=format&fit=crop&w=800&q=80"),
    ("Cushioned Suede Penny Loafers", "SM-FTW-5002", "footwear", 2499, 2999, 15, 16, 7, 8, True, "https://images.unsplash.com/photo-1533867617858-e7b97e060509?auto=format&fit=crop&w=800&q=80"),
    ("Ivory Braided Block-Heel Mules", "SM-FTW-5003", "footwear", 1899, 2299, 27, 14, 7, 6, False, "https://images.unsplash.com/photo-1560343090-f0409e92791a?auto=format&fit=crop&w=800&q=80"),
    ("Canvas Minimalist Court Sneakers", "SM-FTW-5004", "footwear", 2199, 2699, 48, 15, 7, 8, False, "https://images.unsplash.com/photo-1525966222134-fcfa99b8ae77?auto=format&fit=crop&w=800&q=80"),
    ("Jute Espadrille Slip-Ons", "SM-FTW-5005", "footwear", 1199, 1499, 62, 12, 5, 5, False, "https://images.unsplash.com/photo-1595950653106-6c9ebd614d3a?auto=format&fit=crop&w=800&q=80"),
    ("Burnished Cognac Chelsea Boots", "SM-FTW-5006", "footwear", 3499, 4199, 10, 12, 10, 5, False, "https://images.unsplash.com/photo-1638247025967-b4e38f787b76?auto=format&fit=crop&w=800&q=80"),

    # Bags & Accessories (6)
    ("Organic Canvas Everyday Tote", "SM-ACC-6001", "bags-accessories", 999, 1299, 60, 18, 5, 10, True, "https://images.unsplash.com/photo-1544816155-12df9643f363?auto=format&fit=crop&w=800&q=80"),
    ("Structured Vegan Leather Crossbody", "SM-ACC-6002", "bags-accessories", 1799, 2299, 25, 15, 7, 8, True, "https://images.unsplash.com/photo-1548036328-c9fa89d128fa?auto=format&fit=crop&w=800&q=80"),
    ("Kashmiri Modal Paisley Stole", "SM-ACC-6003", "bags-accessories", 899, 1199, 75, 15, 5, 8, False, "https://images.unsplash.com/photo-1520903920243-00d872a2d1c9?auto=format&fit=crop&w=800&q=80"),
    ("Woven Jute & Leather Weekender", "SM-ACC-6004", "bags-accessories", 2999, 3699, 13, 12, 7, 6, False, "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=800&q=80"),
    ("Minimalist Brass-Buckle Belt", "SM-ACC-6005", "bags-accessories", 799, 999, 85, 15, 5, 6, False, "https://images.unsplash.com/photo-1624222247344-550fb60583dc?auto=format&fit=crop&w=800&q=80"),
    ("Handblock Quilted Laptop Sleeve", "SM-ACC-6006", "bags-accessories", 1099, 1399, 42, 15, 5, 8, False, "https://images.unsplash.com/photo-1584917865442-de89df76afd3?auto=format&fit=crop&w=800&q=80"),
]


def seed_all() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    rng = random.Random(42)

    try:
        if db.query(Product).count() > 0:
            print("Database already seeded. Skipping duplicate seed.")
            return

        # 1. Roles & Users
        customer_role = Role(name="customer", description="Storefront shopper")
        seller_role = Role(name="seller", description="Store owner and analytics operator")
        db.add_all([customer_role, seller_role])
        db.flush()

        seller_user = User(
            email="seller@stockmind.ai",
            full_name="Ananya Rao (Seller)",
            phone="+91 98450 11223",
            hashed_password=hash_password("Seller@123"),
            role_id=seller_role.id,
        )
        demo_customer = User(
            email="customer@stockmind.ai",
            full_name="Rohan Verma",
            phone="+91 98201 44556",
            hashed_password=hash_password("Customer@123"),
            role_id=customer_role.id,
        )
        extra_customers = [
            User(
                email=f"shopper{i}@example.in",
                full_name=name,
                phone=f"+91 98100 0000{i}",
                hashed_password=hash_password("Customer@123"),
                role_id=customer_role.id,
            )
            for i, name in enumerate(
                ["Meera Nair", "Vikram Joshi", "Priya Sharma", "Karthik Gowda", "Sneha Kulkarni"], start=1
            )
        ]
        db.add_all([seller_user, demo_customer, *extra_customers])
        db.flush()

        # 2. Categories
        cat_map: dict[str, Category] = {}
        for name, slug, desc in CATEGORIES:
            cat = Category(name=name, slug=slug, description=desc)
            db.add(cat)
            db.flush()
            cat_map[slug] = cat

        # 3. Products, Variants & Images
        product_objs: list[Product] = []
        for idx, (name, sku, cat_slug, price, compare_at, stock, rp, lt, ss, featured, img_url) in enumerate(PRODUCTS):
            slug = name.lower().replace(" ", "-").replace("&", "and")
            p = Product(
                category_id=cat_map[cat_slug].id,
                name=name,
                slug=slug,
                sku=sku,
                description=f"{name} crafted for Indian climates with breathable natural fibers and modern tailoring.",
                specifications="Fabric: Natural Cotton/Linen Blend | Care: Gentle Cold Wash | Origin: Made in India",
                price=Decimal(str(price)),
                compare_at_price=Decimal(str(compare_at)),
                cost_price=Decimal(str(int(price * 0.52))),
                stock_quantity=stock,
                reorder_point=rp,
                lead_time_days=lt,
                safety_stock=ss,
                inbound_stock=0,
                is_active=True,
                is_featured=featured,
                is_demo_data=True,
            )
            db.add(p)
            db.flush()
            db.add(ProductImage(product_id=p.id, url=img_url, alt_text=name, sort_order=0))
            for size in ("S", "M", "L", "XL"):
                db.add(
                    ProductVariant(
                        product_id=p.id,
                        sku=f"{sku}-{size}",
                        size=size,
                        color="Signature",
                        price_delta=Decimal("0.00"),
                        stock_quantity=max(2, stock // 4),
                    )
                )
            product_objs.append(p)

        db.flush()

        # 4. Deterministic 60-day Historical Orders (realistic velocity tiers)
        all_shoppers = [demo_customer, *extra_customers]
        now = datetime.now(timezone.utc)

        # Assign popularity weights so we have clear best-sellers, steady sellers, and slow movers
        weights = []
        for idx in range(len(product_objs)):
            if idx in (0, 1, 2, 6, 12, 13, 18, 24, 30):  # Top sellers
                weights.append(rng.randint(14, 22))
            elif idx in (3, 10, 16, 22, 28, 32):  # Slow movers
                weights.append(rng.randint(1, 2))
            else:
                weights.append(rng.randint(4, 10))

        order_counter = 1000
        for day_offset in range(59, -1, -1):
            order_date = now - timedelta(days=day_offset)
            # Slightly higher weekend volume
            is_wknd = order_date.weekday() >= 5
            daily_orders = rng.randint(4, 7) if is_wknd else rng.randint(2, 5)
            for _ in range(daily_orders):
                order_counter += 1
                shopper = rng.choice(all_shoppers)
                chosen = rng.choices(product_objs, weights=weights, k=rng.randint(1, 3))
                seen_ids = set()
                unique_chosen = []
                for cp in chosen:
                    if cp.id not in seen_ids:
                        seen_ids.add(cp.id)
                        unique_chosen.append(cp)

                subtotal = Decimal("0.00")
                items_list = []
                for cp in unique_chosen:
                    qty = rng.randint(1, 3)
                    line_total = cp.price * qty
                    subtotal += line_total
                    items_list.append((cp, qty, line_total))

                shipping = Decimal("0.00") if subtotal >= Decimal("999.00") else Decimal("79.00")
                total = subtotal + shipping
                ord_obj = Order(
                    order_number=f"SM-HIST-{order_counter}",
                    user_id=shopper.id,
                    customer_name=shopper.full_name,
                    customer_email=shopper.email,
                    customer_phone=shopper.phone,
                    shipping_address="Indiranagar 100ft Road, Bengaluru, Karnataka 560038",
                    status="delivered" if day_offset > 3 else "placed",
                    payment_status="paid" if day_offset > 3 else "cod_pending",
                    subtotal=subtotal,
                    shipping_fee=shipping,
                    total_amount=total,
                    is_demo_data=True,
                    created_at=order_date,
                    updated_at=order_date,
                )
                db.add(ord_obj)
                db.flush()

                for cp, qty, line_total in items_list:
                    db.add(
                        OrderItem(
                            order_id=ord_obj.id,
                            product_id=cp.id,
                            product_name=cp.name,
                            sku=cp.sku,
                            size=rng.choice(["S", "M", "L"]),
                            unit_price=cp.price,
                            quantity=qty,
                            line_total=line_total,
                        )
                    )
                db.add(
                    Payment(
                        order_id=ord_obj.id,
                        method="demo_upi",
                        status="completed",
                        amount=total,
                        reference=f"SEED-{ord_obj.order_number}",
                        created_at=order_date,
                    )
                )

        db.flush()

        # 5. Seed Return Requests (including timely resellable returns for Return-Aware Optimization)
        recent_orders = db.query(Order).order_by(Order.id.desc()).limit(20).all()
        reasons = [
            "Size too small / fit issue",
            "Size too large",
            "Color slightly different from photo",
            "Changed mind after delivery",
            "Fabric texture not as expected",
        ]
        # Attach returns to specific high-velocity items so return-aware savings show clearly
        target_skus = ["SM-ETH-1003", "SM-SHT-3002", "SM-DNM-4002", "SM-ETH-1001", "SM-FTW-5002"]
        target_products = [p for p in product_objs if p.sku in target_skus]

        for idx, tp in enumerate(target_products):
            ord_ref = recent_orders[idx % len(recent_orders)]
            req = ReturnRequest(
                order_id=ord_ref.id,
                reason=reasons[idx % len(reasons)],
                status="inspected" if idx < 4 else "requested",
                requested_at=now - timedelta(days=2),
                inspected_at=(now - timedelta(days=1)) if idx < 4 else None,
                notes="Seeded demo return record",
                is_demo_data=True,
            )
            db.add(req)
            db.flush()
            resellable_qty = 10 if tp.sku == "SM-ETH-1003" else (6 if idx < 4 else 0)
            total_ret_qty = max(resellable_qty, 4)
            db.add(
                ReturnItem(
                    return_id=req.id,
                    product_id=tp.id,
                    quantity=total_ret_qty,
                    condition="good" if idx < 4 else "pending_inspection",
                    inspection_outcome="resellable" if idx < 4 else "pending",
                    resellable_quantity=resellable_qty,
                    expected_resale_date=date.today() + timedelta(days=2),
                    restocked_to_inventory=False,
                )
            )

        db.commit()

        # 6. Run initial ML Demand Forecast, Return Risk, and Inventory Recommendations
        run_demand_forecast(db, horizon_days=7)
        train_and_predict_return_risk(db)
        generate_inventory_recommendations(db)
        print("StockMind AI seed completed successfully (36 products, 60-day order history, returns, ML forecasts).")
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
