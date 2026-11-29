from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import httpx
from fastapi.testclient import TestClient

from app.main import app
from app.services.competitor_search_service import clear_search_cache

client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_google_shopping_search_requires_seller():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    res = client.get(
        "/api/v1/seller/pricing/products/1/competitors/search",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert res.status_code == 403


def test_google_shopping_unconfigured_returns_no_fake_data():
    clear_search_cache()
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    headers = {"Authorization": f"Bearer {seller_token}"}

    with patch("app.services.competitor_search_service.get_settings") as mock_settings:
        mock_settings.return_value = SimpleNamespace(SERPAPI_API_KEY="", GROQ_API_KEY="", GROQ_LLM_MODEL="openai/gpt-oss-120b")
        res = client.get("/api/v1/seller/pricing/products/1/competitors/search", headers=headers)

    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "provider_unconfigured"
    assert body["available"] is False
    assert body["candidates"] == []


def test_google_shopping_mocked_provider_cache_ssrf_and_no_secret_leak():
    clear_search_cache()
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    headers = {"Authorization": f"Bearer {seller_token}"}

    overview = client.get("/api/v1/seller/pricing/overview", headers=headers).json()
    prod = overview["items"][0]
    pid = prod["product_id"]

    fake_serp_payload = {
        "shopping_results": [
            {
                "product_id": "gs-1",
                "title": f"{prod['name']} Handloom Edition",
                "source": "Myntra",
                "price": "₹1,499",
                "extracted_price": 1499.0,
                "delivery": "Free delivery",
                "thumbnail": "https://img.example.com/shirt1.jpg",
                "product_link": "https://www.myntra.com/shirts/test-1",
                "snippet": "100% cotton regular fit",
            },
            {
                "product_id": "gs-2",
                "title": "Linen Resort Shirt",
                "source": "Amazon.in",
                "price": "₹1,299",
                "extracted_price": 1299.0,
                "delivery": "₹60 delivery",
                "thumbnail": "",  # Missing thumbnail handled safely
                "product_link": "https://www.amazon.in/dp/B0TESTSHOP",
            },
            {
                "product_id": "gs-ssrf",
                "title": "Malicious SSRF Candidate",
                "source": "Evil",
                "price": "₹999",
                "extracted_price": 999.0,
                "product_link": "http://127.0.0.1:8001/internal",  # Must be filtered out
            },
        ]
    }

    class FakeResp:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return fake_serp_payload

    fake_client = AsyncMock()
    fake_client.__aenter__.return_value = fake_client
    fake_client.get.return_value = FakeResp()

    with (
        patch("app.services.competitor_search_service.get_settings") as mock_s1,
        patch("app.services.competitor_service.get_settings") as mock_s2,
        patch("app.services.competitor_search_service.httpx.AsyncClient", return_value=fake_client),
    ):
        mock_s1.return_value = SimpleNamespace(SERPAPI_API_KEY="serp_secret_do_not_leak", GROQ_API_KEY="", GROQ_LLM_MODEL="x")
        mock_s2.return_value = SimpleNamespace(GROQ_API_KEY="", GROQ_LLM_MODEL="x")

        r1 = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors/search", headers=headers)
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1["status"] == "ok"
        assert b1["cached"] is False
        assert "India" in b1["query"]
        assert "serp_secret_do_not_leak" not in r1.text
        assert len(b1["candidates"]) == 2  # SSRF candidate excluded
        assert b1["candidates"][0]["effective_price"] == 1499.0
        assert b1["candidates"][1]["effective_price"] == 1359.0  # 1299 + 60
        assert b1["candidates"][1]["thumbnail_url"] is None

        # Second call uses cache
        r2 = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors/search", headers=headers)
        assert r2.status_code == 200
        assert r2.json()["cached"] is True

        # Refresh=true bypasses cache
        r3 = client.get(f"/api/v1/seller/pricing/products/{pid}/competitors/search?refresh=true", headers=headers)
        assert r3.status_code == 200
        assert r3.json()["cached"] is False


def test_google_shopping_rate_limit_handled_safely():
    clear_search_cache()
    seller_token = _login("seller@stockmind.ai", "Seller@123")
    headers = {"Authorization": f"Bearer {seller_token}"}

    req = httpx.Request("GET", "https://serpapi.com/search.json")
    resp_429 = httpx.Response(429, request=req)

    class RateLimitedResp:
        def raise_for_status(self):
            raise httpx.HTTPStatusError("429", request=req, response=resp_429)

    fake_client = AsyncMock()
    fake_client.__aenter__.return_value = fake_client
    fake_client.get.return_value = RateLimitedResp()

    with (
        patch("app.services.competitor_search_service.get_settings") as mock_s,
        patch("app.services.competitor_search_service.httpx.AsyncClient", return_value=fake_client),
    ):
        mock_s.return_value = SimpleNamespace(SERPAPI_API_KEY="test_key", GROQ_API_KEY="", GROQ_LLM_MODEL="x")
        res = client.get("/api/v1/seller/pricing/products/1/competitors/search", headers=headers)

    assert res.status_code == 200
    assert res.json()["status"] == "rate_limited"
    assert res.json()["candidates"] == []
