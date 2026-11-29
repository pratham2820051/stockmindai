from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.competitor_extract_service import (
    infer_product_domain_and_query,
    inspect_competitor_url,
    validate_safe_public_url,
)

client = TestClient(app)


def _login(email: str, password: str) -> str:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def test_realme_buds_classified_as_electronics_not_footwear():
    fake_prod = SimpleNamespace(
        name="REALME BUDS",
        description="True wireless stereo bluetooth earbuds with ANC",
        category=SimpleNamespace(name="Footwear"),  # Intentionally wrong DB category
    )
    inferred = infer_product_domain_and_query(fake_prod)
    assert inferred["inferred_category"] == "Electronics & Audio"
    assert "realme" in inferred["search_query"].lower()
    assert "earbuds" in inferred["search_query"].lower()
    assert "footwear" not in inferred["search_query"].lower()


@pytest.mark.anyio
async def test_jsonld_extraction_captcha_and_redirect_ssrf():
    # 1. Domain allowlist & SSRF checks
    with pytest.raises(ValueError):
        validate_safe_public_url("http://127.0.0.1:8001/admin")
    with pytest.raises(ValueError):
        validate_safe_public_url("https://untrusted-random-site.xyz/item")

    # 2. Permitted page with schema.org JSON-LD Product & Offer
    sample_html = """
    <html><head>
      <script type="application/ld+json">
        {
          "@context": "https://schema.org/",
          "@type": "Product",
          "name": "Kochi Linen Resort Shirt",
          "image": "https://m.media-amazon.com/images/I/sample.jpg",
          "brand": {"@type": "Brand", "name": "Artisanal Loom"},
          "offers": {"@type": "Offer", "priceCurrency": "INR", "price": "1499"}
        }
      </script>
    </head><body></body></html>
    """

    class OkResp:
        status_code = 200
        headers = {}
        content = sample_html.encode("utf-8")

        def raise_for_status(self):
            return None

    fake_client = AsyncMock()
    fake_client.__aenter__.return_value = fake_client
    fake_client.get.return_value = OkResp()

    with patch("app.services.competitor_extract_service.httpx.AsyncClient", return_value=fake_client):
        res = await inspect_competitor_url("https://www.amazon.in/dp/B0TEST123")
    assert res["status"] == "ok"
    assert res["title"] == "Kochi Linen Resort Shirt"
    assert res["listed_price"] == 1499.0
    assert res["currency"] == "INR"
    assert res["image_url"] == "https://m.media-amazon.com/images/I/sample.jpg"

    # 3. CAPTCHA / 403 page -> extraction_unavailable, never bypassed
    class ForbiddenResp:
        status_code = 403
        headers = {}
        content = b"Access Denied"

    fake_client.get.return_value = ForbiddenResp()
    with patch("app.services.competitor_extract_service.httpx.AsyncClient", return_value=fake_client):
        blocked = await inspect_competitor_url("https://www.flipkart.com/p/itm123")
    assert blocked["status"] == "extraction_unavailable"
    assert blocked["manual_price_required"] is True

    # 4. Redirect to internal IP blocked
    class RedirectResp:
        status_code = 302
        headers = {"location": "http://127.0.0.1:8001/health"}
        content = b""

    fake_client.get.return_value = RedirectResp()
    with patch("app.services.competitor_extract_service.httpx.AsyncClient", return_value=fake_client):
        with pytest.raises(ValueError):
            await inspect_competitor_url("https://www.amazon.in/dp/B0REDIRECT")


def test_inspect_url_endpoint_requires_seller():
    cust_token = _login("customer@stockmind.ai", "Customer@123")
    res = client.post(
        "/api/v1/seller/pricing/products/1/competitors/inspect-url",
        headers={"Authorization": f"Bearer {cust_token}"},
        json={"product_url": "https://www.amazon.in/dp/B0TEST"},
    )
    assert res.status_code == 403
