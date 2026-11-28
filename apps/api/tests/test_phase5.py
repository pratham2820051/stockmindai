import uuid
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_phase5_customer_recommendations():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    hdrs = {"Authorization": f"Bearer {cust_token}"}

    home = client.get("/api/v1/recommendations/home", headers=hdrs)
    assert home.status_code == 200
    hdata = home.json()
    assert len(hdata["trending"]) > 0
    assert len(hdata["recommended_for_you"]) > 0
    assert all(p["stock_quantity"] > 0 for p in hdata["trending"])

    pid = hdata["trending"][0]["id"]
    ev = client.post("/api/v1/customer/events", headers=hdrs, json={"product_id": pid, "event_type": "view"})
    assert ev.status_code == 200

    prod_recs = client.get(f"/api/v1/recommendations/product/{pid}")
    assert prod_recs.status_code == 200
    pdata = prod_recs.json()
    assert len(pdata["similar_products"]) > 0
    assert len(pdata["complete_the_look"]) > 0

    cart_recs = client.get("/api/v1/recommendations/cart", headers=hdrs)
    assert cart_recs.status_code == 200
    assert "suggested_addons" in cart_recs.json()


def test_phase5_returns_and_exchanges_inventory_rules():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    c_hdrs = {"Authorization": f"Bearer {cust_token}"}
    s_hdrs = {"Authorization": f"Bearer {seller_token}"}

    # Find a product with ample stock
    prod = client.get("/api/v1/catalog/products?search=SM-ACC-6003").json()["items"][0]
    pid = prod["id"]
    start_stock = prod["stock_quantity"]

    # Customer places order for 2 units
    order = client.post(
        "/api/v1/orders/checkout",
        headers=c_hdrs,
        json={
            "customer_name": "Rohan Verma",
            "customer_email": "customer@stockmind.ai",
            "customer_phone": "+91 98201 44556",
            "shipping_address": "Indiranagar, Bengaluru",
            "payment_method": "demo_cod",
            "items": [{"product_id": pid, "quantity": 2}],
        },
    ).json()
    oid = order["id"]

    # Stock after purchase: start_stock - 2
    after_buy = client.get(f"/api/v1/catalog/products/{prod['slug']}").json()["stock_quantity"]
    assert after_buy == start_stock - 2

    # Seller marks order delivered
    deliv = client.patch(f"/api/v1/orders/seller/{oid}/status", headers=s_hdrs, json={"status": "delivered"})
    assert deliv.status_code == 200

    # Customer requests return for 1 unit -> stock must NOT increase yet
    ret = client.post(
        "/api/v1/returns/my",
        headers=c_hdrs,
        json={
            "order_id": oid,
            "product_id": pid,
            "quantity": 1,
            "request_type": "return",
            "reason": "Wrong size",
            "customer_notes": "Need a different size",
            "idempotency_key": f"ret-{uuid.uuid4().hex}",
        },
    )
    assert ret.status_code == 200, ret.text
    rid = ret.json()["id"]
    ritem_id = ret.json()["items"][0]["id"]
    assert client.get(f"/api/v1/catalog/products/{prod['slug']}").json()["stock_quantity"] == after_buy

    # Seller approves return -> stock STILL must NOT increase
    app_res = client.post(
        f"/api/v1/seller/returns/{rid}/decision",
        headers=s_hdrs,
        json={"decision": "approve", "reason": "Eligible return"},
    )
    assert app_res.status_code == 200
    assert client.get(f"/api/v1/catalog/products/{prod['slug']}").json()["stock_quantity"] == after_buy

    # Seller marks received, inspects as resellable -> stock increases by 1
    rec_res = client.post(f"/api/v1/seller/returns/{rid}/receive", headers=s_hdrs)
    assert rec_res.status_code == 200
    comp_res = client.post(
        f"/api/v1/seller/returns/items/{ritem_id}/resolve",
        headers=s_hdrs,
        json={"condition": "good", "inspection_outcome": "resellable", "resellable_quantity": 1},
    )
    assert comp_res.status_code == 200
    assert comp_res.json()["mock_refund_status"] == "mock_refunded"
    assert client.get(f"/api/v1/catalog/products/{prod['slug']}").json()["stock_quantity"] == after_buy + 1

    # Customer requests exchange for the 2nd unit -> Seller approves -> replacement stock deducted atomically
    ex = client.post(
        "/api/v1/returns/my",
        headers=c_hdrs,
        json={
            "order_id": oid,
            "product_id": pid,
            "quantity": 1,
            "request_type": "exchange",
            "reason": "Wrong size",
            "replacement_product_id": pid,
            "idempotency_key": f"ex-{uuid.uuid4().hex}",
        },
    )
    assert ex.status_code == 200, ex.text
    ex_id = ex.json()["id"]
    ex_app = client.post(
        f"/api/v1/seller/returns/{ex_id}/decision",
        headers=s_hdrs,
        json={"decision": "approve", "reason": "Exchange approved"},
    )
    assert ex_app.status_code == 200
    assert ex_app.json()["exchange_status"] == "reserved"
    assert client.get(f"/api/v1/catalog/products/{prod['slug']}").json()["stock_quantity"] == after_buy


def test_phase5_pricing_advisor_and_approval():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    s_hdrs = {"Authorization": f"Bearer {seller_token}"}

    # Customer blocked
    assert client.get("/api/v1/seller/pricing/overview", headers={"Authorization": f"Bearer {cust_token}"}).status_code == 403

    ov = client.get("/api/v1/seller/pricing/overview", headers=s_hdrs)
    assert ov.status_code == 200
    items = ov.json()["items"]
    assert len(items) > 0

    sim = client.post(
        "/api/v1/seller/pricing/simulate",
        headers=s_hdrs,
        json={"cost_price": 600, "proposed_price": 1200, "expected_units": 20, "discount_pct": 10},
    )
    assert sim.status_code == 200
    assert sim.json()["effective_price"] == 1080.0
    assert sim.json()["is_estimate"] is True

    # Approve price change and restore original price to keep demo data clean
    target = items[0]
    orig_price = target["current_price"]
    app_res = client.post(
        "/api/v1/seller/pricing/approve",
        headers=s_hdrs,
        json={"product_id": target["product_id"], "new_price": orig_price + 50, "reason": "Test approval"},
    )
    assert app_res.status_code == 200
    # Restore
    client.post(
        "/api/v1/seller/pricing/approve",
        headers=s_hdrs,
        json={"product_id": target["product_id"], "new_price": orig_price, "reason": "Restore demo price"},
    )
    hist = client.get("/api/v1/seller/pricing/history", headers=s_hdrs)
    assert hist.status_code == 200
    assert len(hist.json()) >= 2


def test_phase5_shopping_assistant_and_marketing():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    seller_token = _login("seller@stockmind.ai", "Seller@123")

    # Customer shopping assistant budget query
    chat = client.post(
        "/api/v1/shopping-assistant/chat",
        headers={"Authorization": f"Bearer {cust_token}", "X-Cart-Session": "test-shop-sess"},
        json={"message": "Show me kurtas under 1500", "language": "en"},
    )
    assert chat.status_code == 200, chat.text
    cdata = chat.json()
    assert len(cdata["reply"]) > 5

    # Seller marketing studio (customer blocked)
    assert client.get("/api/v1/seller/marketing/suggestions", headers={"Authorization": f"Bearer {cust_token}"}).status_code == 403

    s_hdrs = {"Authorization": f"Bearer {seller_token}"}
    sugg = client.get("/api/v1/seller/marketing/suggestions", headers=s_hdrs)
    assert sugg.status_code == 200
    pid = sugg.json()["suggestions"][0]["product_id"]

    gen = client.post(
        "/api/v1/seller/marketing/campaigns/generate",
        headers=s_hdrs,
        json={
            "product_id": pid,
            "campaign_type": "clearance_campaign",
            "channel": "instagram",
            "language": "en",
            "discount_text": "15% OFF",
        },
    )
    assert gen.status_code == 200, gen.text
    cid = gen.json()["id"]

    upd = client.patch(
        f"/api/v1/seller/marketing/campaigns/{cid}",
        headers=s_hdrs,
        json={"status": "saved", "headline": "Updated Clearance Headline"},
    )
    assert upd.status_code == 200
    assert upd.json()["status"] == "saved"
