import threading
import uuid
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_health_and_catalog():
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    cats = client.get("/api/v1/catalog/categories")
    assert cats.status_code == 200
    assert len(cats.json()) >= 6

    prods = client.get("/api/v1/catalog/products?page_size=20")
    assert prods.status_code == 200
    data = prods.json()
    assert data["total"] >= 36
    assert len(data["items"]) == 20


def test_customer_auth_and_seller_authorization_guard():
    unique_email = f"buyer_{uuid.uuid4().hex[:6]}@test.in"
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": unique_email, "full_name": "Test Buyer", "phone": "9876543210", "password": "Password@123"},
    )
    assert reg.status_code == 201, reg.text
    cust_token = reg.json()["access_token"]

    # Customer must NOT access seller or copilot endpoints
    r_seller = client.get("/api/v1/seller/overview", headers={"Authorization": f"Bearer {cust_token}"})
    assert r_seller.status_code == 403

    r_copilot = client.post(
        "/api/v1/copilot/chat",
        headers={"Authorization": f"Bearer {cust_token}"},
        json={"message": "What should I restock?", "language": "en"},
    )
    assert r_copilot.status_code == 403


def test_cart_checkout_idempotency_and_inventory_deduction():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    seller_token = _login("seller@stockmind.ai", "Seller@123")

    # Pick a product with plenty of stock
    prods = client.get("/api/v1/catalog/products?search=SM-ACC-6005").json()["items"]
    prod = prods[0]
    initial_stock = prod["stock_quantity"]
    assert initial_stock >= 5

    # Add to cart
    add_res = client.post(
        "/api/v1/cart/items",
        headers={"Authorization": f"Bearer {cust_token}"},
        json={"product_id": prod["id"], "quantity": 2},
    )
    assert add_res.status_code == 200
    assert add_res.json()["item_count"] >= 2

    # Checkout with idempotency key
    idem_key = f"idem-{uuid.uuid4().hex}"
    checkout_payload = {
        "customer_name": "Rohan Verma",
        "customer_email": "customer@stockmind.ai",
        "customer_phone": "+91 98201 44556",
        "shipping_address": "MG Road, Bengaluru 560001",
        "payment_method": "demo_cod",
        "idempotency_key": idem_key,
    }
    o1 = client.post("/api/v1/orders/checkout", headers={"Authorization": f"Bearer {cust_token}"}, json=checkout_payload)
    assert o1.status_code == 201, o1.text
    order_id = o1.json()["id"]

    # Duplicate checkout with same idempotency_key returns existing order without deducting stock again
    o2 = client.post("/api/v1/orders/checkout", headers={"Authorization": f"Bearer {cust_token}"}, json=checkout_payload)
    assert o2.status_code == 201
    assert o2.json()["id"] == order_id

    # Verify stock deducted exactly once (by 2)
    after_prod = client.get(f"/api/v1/catalog/products/{prod['slug']}").json()
    assert after_prod["stock_quantity"] == initial_stock - 2

    # Verify seller sees the order
    seller_orders = client.get("/api/v1/orders/seller", headers={"Authorization": f"Bearer {seller_token}"}).json()
    assert any(o["id"] == order_id for o in seller_orders)


def test_concurrent_orders_cannot_oversell():
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    cats = client.get("/api/v1/catalog/categories").json()
    sku = f"SM-CONC-{uuid.uuid4().hex[:6]}"
    created = client.post(
        "/api/v1/catalog/products",
        headers={"Authorization": f"Bearer {seller_token}"},
        json={
            "category_id": cats[0]["id"],
            "name": f"Limited Edition Scarf {sku}",
            "sku": sku,
            "price": 999,
            "stock_quantity": 1,
        },
    )
    assert created.status_code == 201, created.text
    pid = created.json()["id"]

    results = []

    def place_order():
        r = client.post(
            "/api/v1/orders/checkout",
            json={
                "customer_name": "Concurrent Buyer",
                "customer_email": "conc@test.in",
                "customer_phone": "9999999999",
                "shipping_address": "Koramangala, Bengaluru",
                "payment_method": "demo_cod",
                "items": [{"product_id": pid, "quantity": 1}],
            },
        )
        results.append(r.status_code)

    t1 = threading.Thread(target=place_order)
    t2 = threading.Thread(target=place_order)
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    # Deactivate temporary test product so it does not pollute live demo recommendations
    client.patch(
        f"/api/v1/catalog/products/{pid}",
        headers={"Authorization": f"Bearer {seller_token}"},
        json={"is_active": False},
    )

    assert sorted(results) == [201, 409], f"Expected one 201 and one 409, got {results}"


def test_seller_intelligence_forecasting_returns_inventory_and_copilot():
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    headers = {"Authorization": f"Bearer {seller_token}"}

    # 1. Sales intelligence
    sales = client.get("/api/v1/seller/analytics/sales", headers=headers)
    assert sales.status_code == 200
    sdata = sales.json()
    assert len(sdata["top_products"]) > 0
    assert len(sdata["categories"]) > 0

    # 2. Demand forecasting
    fc = client.get("/api/v1/seller/forecasting", headers=headers)
    assert fc.status_code == 200
    fcdata = fc.json()
    assert fcdata["run"]["mae"] is not None
    assert len(fcdata["results"]) >= 30

    # 3. Return analytics & predictions
    ret = client.get("/api/v1/seller/returns", headers=headers)
    assert ret.status_code == 200
    preds = client.get("/api/v1/seller/returns/predictions", headers=headers)
    assert preds.status_code == 200
    assert preds.json()["is_simulated"] is True

    # 4. Return-aware inventory optimization & what-if simulator
    recs = client.get("/api/v1/seller/inventory/recommendations", headers=headers)
    assert recs.status_code == 200
    assert len(recs.json()["items"]) > 0

    sim = client.post(
        "/api/v1/seller/inventory/simulate",
        headers=headers,
        json={
            "forecast_demand": 120,
            "current_stock": 45,
            "safety_stock": 0,
            "lead_time_days": 7,
            "inbound_units": 0,
            "expected_resellable_returns": 10,
        },
    )
    assert sim.status_code == 200
    sim_data = sim.json()
    assert sim_data["reorder_without_returns"] == 75
    assert sim_data["recommended_reorder"] == 65
    assert sim_data["units_saved_by_returns"] == 10

    # 5. Copilot multilingual tool calling (EN, HI, KN)
    for lang, msg in [
        ("en", "Which products should I restock next week?"),
        ("hi", "मुझे अगले हफ्ते कौन से उत्पाद रीस्टॉक करने चाहिए?"),
        ("kn", "ಮುಂದಿನ ವಾರ ನಾನು ಯಾವ ಉತ್ಪನ್ನಗಳನ್ನು ಮರುಪೂರಣ ಮಾಡಬೇಕು?"),
    ]:
        c_res = client.post(
            "/api/v1/copilot/chat",
            headers=headers,
            json={"message": msg, "language": lang},
        )
        assert c_res.status_code == 200, c_res.text
        cdata = c_res.json()
        assert cdata["language"] == lang
        assert len(cdata["tool_calls"]) > 0
        assert len(cdata["reply"]) > 10
