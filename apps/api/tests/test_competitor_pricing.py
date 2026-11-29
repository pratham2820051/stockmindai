from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient

from app.main import app
from app.services.competitor_service import _is_listing_stale, compute_competitive_recommendation

client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_competitor_endpoints_require_seller_role():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    headers = {"Authorization": f"Bearer {cust_token}"}
    assert client.get("/api/v1/seller/pricing/products/1/competitors", headers=headers).status_code == 403
    assert (
        client.post(
            "/api/v1/seller/pricing/products/1/competitors",
            headers=headers,
            json={
                "marketplace_name": "Amazon",
                "competitor_product_name": "Test Kurta",
                "product_url": "https://www.amazon.in/dp/B0TEST123",
                "listed_price": 1299,
            },
        ).status_code
        == 403
    )


def test_competitor_ssrf_guard_and_lifecycle():
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    headers = {"Authorization": f"Bearer {seller_token}"}

    # Pick first product from pricing overview
    overview = client.get("/api/v1/seller/pricing/overview", headers=headers).json()
    prod = overview["items"][0]
    pid = prod["product_id"]

    # 1. SSRF URLs blocked
    for bad_url in (
        "http://localhost:8001/health",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "ftp://example.com/item",
    ):
        bad = client.post(
            f"/api/v1/seller/pricing/products/{pid}/competitors",
            headers=headers,
            json={
                "marketplace_name": "Amazon",
                "competitor_product_name": "Bad SSRF",
                "product_url": bad_url,
                "listed_price": 1200,
            },
        )
        assert bad.status_code == 400, f"Expected 400 for {bad_url}"

    # 2. Missing competitor data returns Insufficient Market Data & no fabricated listings
    empty_res = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors", headers=headers)
    assert empty_res.status_code == 200
    empty_body = empty_res.json()
    assert empty_body["live_provider_status"]["available"] is False
    if empty_body["market_summary"]["comparable_count"] == 0:
        assert empty_body["combined_recommendation"]["decision"] == "Insufficient Market Data"

    # 3. Add two valid competitor listings (Amazon + Flipkart)
    c1 = client.post(
        f"/api/v1/seller/pricing/products/{pid}/competitors",
        headers=headers,
        json={
            "marketplace_name": "Amazon",
            "competitor_product_name": prod["name"],
            "product_url": "https://www.amazon.in/dp/B0STOCKMIND1",
            "listed_price": 1500,
            "delivery_fee": 50,
            "brand": "Artisanal Loom",
            "specifications": "Handloom cotton, regular fit",
            "size_or_variant": "M",
        },
    )
    assert c1.status_code == 201, c1.text
    c1_data = c1.json()
    assert c1_data["effective_price"] == 1550.0
    assert c1_data["source_type"] == "manual"
    assert c1_data["verification_status"] == "seller_entered"

    c2 = client.post(
        f"/api/v1/seller/pricing/products/{pid}/competitors",
        headers=headers,
        json={
            "marketplace_name": "Flipkart",
            "competitor_product_name": f"{prod['name']} Classic",
            "product_url": "https://www.flipkart.com/p/itm123456",
            "listed_price": 1700,
            "delivery_fee": 0,
            "brand": "Heritage Craft",
            "specifications": "Handloom cotton",
            "size_or_variant": "M",
        },
    )
    assert c2.status_code == 201, c2.text
    c2_data = c2.json()

    # Confirm both matches so they are guaranteed comparable
    assert (
        client.patch(
            f"/api/v1/seller/pricing/competitors/{c1_data['id']}/match",
            headers=headers,
            json={"match_status": "confirmed", "match_classification": "exact_match"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/v1/seller/pricing/competitors/{c2_data['id']}/match",
            headers=headers,
            json={"match_status": "confirmed", "match_classification": "close_alternative"},
        ).status_code
        == 200
    )

    # 4. Verify market summary calculations
    summary_res = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors", headers=headers).json()
    ms = summary_res["market_summary"]
    assert ms["comparable_count"] >= 2
    assert ms["lowest_price"] == 1550.0
    assert ms["highest_price"] == 1700.0
    assert ms["median_price"] == 1625.0

    # 5. Reject second listing -> median updates to 1550.0
    client.patch(
        f"/api/v1/seller/pricing/competitors/{c2_data['id']}/match",
        headers=headers,
        json={"match_status": "rejected"},
    )
    summary_after = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors", headers=headers).json()
    assert summary_after["market_summary"]["median_price"] == 1550.0

    # Cleanup test listings
    assert client.delete(f"/api/v1/seller/pricing/competitors/{c1_data['id']}", headers=headers).status_code == 200
    assert client.delete(f"/api/v1/seller/pricing/competitors/{c2_data['id']}", headers=headers).status_code == 200


def test_minimum_margin_floor_and_stale_detection():
    # Minimum margin floor prevents recommending below profitable price
    rec = compute_competitive_recommendation(
        pricing_item={
            "current_price": 1200,
            "cost_price": 900,  # 25% margin floor = 900 / 0.75 = 1200
            "sales_velocity": 10,
            "stock_quantity": 40,
            "recommended_action": "maintain_current_price",
            "suggested_min_price": 1200,
            "suggested_max_price": 1200,
            "explanation": "Balanced",
        },
        market_summary={
            "sufficient_data": True,
            "comparable_count": 3,
            "median_price": 800,
            "seller_diff_pct": 50.0,
            "has_stale_data": False,
        },
        min_margin_pct=25.0,
    )
    assert rec["suggested_min_price"] >= 1200
    assert rec["decision"] == "Keep Current Price"

    # Stale timestamp > 7 days
    old_dt = datetime.now(timezone.utc) - timedelta(days=10)
    assert _is_listing_stale(old_dt) is True
    assert _is_listing_stale(datetime.now(timezone.utc)) is False
