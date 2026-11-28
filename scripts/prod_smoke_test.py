"""
Non-destructive production smoke test for StockMind AI.
Usage:
  python scripts/prod_smoke_test.py --api-url https://<render-url> --web-url https://<vercel-url>
"""
import argparse
import sys
import httpx


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", required=True, help="Base Render URL, e.g. https://stockmind-api.onrender.com")
    parser.add_argument("--web-url", required=True, help="Base Vercel URL, e.g. https://stockmindai.vercel.app")
    args = parser.parse_args()

    api = args.api_url.rstrip("/")
    web = args.web_url.rstrip("/")

    with httpx.Client(timeout=20.0, follow_redirects=True) as client:
        # 1. Frontend SPA routes
        for route in ["/", "/shop", "/seller", "/seller/copilot", "/seller/pricing", "/seller/marketing"]:
            r = client.get(f"{web}{route}")
            assert r.status_code == 200, f"Frontend {route} returned {r.status_code}"
            assert "<div id=\"root\">" in r.text, f"Frontend {route} missing SPA root"
        print("OK: Frontend SPA routes returned 200")

        # 2. Backend health & public catalog
        h = client.get(f"{api}/health")
        assert h.status_code == 200 and h.json().get("status") == "ok", f"Health failed: {h.text}"

        cats = client.get(f"{api}/api/v1/catalog/categories")
        assert cats.status_code == 200 and len(cats.json()) >= 6, "Categories check failed"

        prods = client.get(f"{api}/api/v1/catalog/products?page_size=5")
        assert prods.status_code == 200 and len(prods.json().get("items", [])) > 0, "Products check failed"

        recs = client.get(f"{api}/api/v1/recommendations/home")
        assert recs.status_code == 200 and "trending" in recs.json(), "Recommendations check failed"

        policy = client.get(f"{api}/api/v1/returns/policy")
        assert policy.status_code == 200, "Return policy check failed"

        # 3. Unauthenticated seller routes must return 401
        unauth = client.get(f"{api}/api/v1/seller/overview")
        assert unauth.status_code == 401, f"Expected 401 on unauth seller overview, got {unauth.status_code}"

        print("OK: Backend health, catalog, recommendations, return policy & auth guard verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
