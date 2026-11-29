import logging
import re
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.catalog import Product
from app.services.competitor_service import (
    _deterministic_match_classification,
    classify_competitor_match,
    validate_competitor_url,
)

logger = logging.getLogger("stockmind.competitor_search")

SEARCH_CACHE_TTL_SECONDS = 1800  # 30 minutes
_SEARCH_CACHE: Dict[int, tuple[float, Dict[str, Any]]] = {}

_PRICE_NUM_RE = re.compile(r"[\d,]+(?:\.\d+)?")


def clear_search_cache() -> None:
    _SEARCH_CACHE.clear()


def build_shopping_query(product: Product) -> str:
    cat_name = product.category.name if product.category else ""
    parts = [product.name.strip()]
    if cat_name and cat_name.lower() not in product.name.lower():
        parts.append(cat_name.strip())
    parts.append("India")
    return " ".join(parts)[:180]


def _parse_price_and_currency(raw_price: Any, extracted_price: Any = None) -> tuple[Optional[float], str]:
    if extracted_price is not None:
        try:
            val = float(extracted_price)
            if val > 0:
                text = str(raw_price or "")
                currency = "USD" if "$" in text else ("EUR" if "€" in text else "INR")
                return round(val, 2), currency
        except (TypeError, ValueError):
            pass

    text = str(raw_price or "").strip()
    if not text:
        return None, "INR"
    currency = "USD" if "$" in text else ("EUR" if "€" in text else "INR")
    m = _PRICE_NUM_RE.search(text)
    if not m:
        return None, currency
    try:
        return round(float(m.group(0).replace(",", "")), 2), currency
    except ValueError:
        return None, currency


def _parse_delivery_fee(raw_delivery: Any) -> tuple[Optional[float], str]:
    if not raw_delivery:
        return None, "Delivery fee not specified"
    text = str(raw_delivery).strip()
    low = text.lower()
    if "free" in low:
        return 0.0, "Free delivery"
    m = _PRICE_NUM_RE.search(text)
    if m:
        try:
            fee = round(float(m.group(0).replace(",", "")), 2)
            return fee, text
        except ValueError:
            pass
    return None, text


async def search_google_shopping_candidates(
    db: Session,
    product_id: int,
    refresh: bool = False,
) -> Dict[str, Any]:
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise ValueError("Product not found")

    query = build_shopping_query(product)
    settings = get_settings()
    now_ts = time.time()

    if not refresh and product_id in _SEARCH_CACHE:
        cached_at, cached_payload = _SEARCH_CACHE[product_id]
        if now_ts - cached_at < SEARCH_CACHE_TTL_SECONDS:
            return {**cached_payload, "cached": True}

    if not settings.SERPAPI_API_KEY:
        return {
            "product_id": product.id,
            "query": query,
            "provider": "serpapi_google_shopping",
            "status": "provider_unconfigured",
            "available": False,
            "cached": False,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "candidates": [],
            "message": "Live Google Shopping search requires SERPAPI_API_KEY in the backend .env. Use 'Add Competitor Manually' below.",
        }

    params = {
        "engine": "google_shopping",
        "q": query,
        "gl": "in",
        "hl": "en",
        "location": "India",
        "num": 15,
        "api_key": settings.SERPAPI_API_KEY,
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get("https://serpapi.com/search.json", params=params)
            resp.raise_for_status()
            payload = resp.json()
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        msg = (
            "Google Shopping search rate limit reached. Please retry shortly."
            if code == 429
            else f"Google Shopping provider returned HTTP {code}."
        )
        return {
            "product_id": product.id,
            "query": query,
            "provider": "serpapi_google_shopping",
            "status": "rate_limited" if code == 429 else "provider_error",
            "available": False,
            "cached": False,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "candidates": [],
            "message": msg,
        }
    except Exception as exc:
        logger.warning("SerpApi Google Shopping request failed: %s", exc)
        return {
            "product_id": product.id,
            "query": query,
            "provider": "serpapi_google_shopping",
            "status": "provider_error",
            "available": False,
            "cached": False,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "candidates": [],
            "message": "Unable to reach Google Shopping search provider right now.",
        }

    raw_results = payload.get("shopping_results") or []
    retrieved_at = datetime.now(timezone.utc).isoformat()
    candidates: List[Dict[str, Any]] = []

    for idx, item in enumerate(raw_results[:15]):
        title = str(item.get("title") or "").strip()
        raw_url = str(item.get("product_link") or item.get("link") or "").strip()
        if not title or not raw_url:
            continue

        try:
            safe_url = validate_competitor_url(raw_url)
        except ValueError:
            continue

        listed_price, currency = _parse_price_and_currency(item.get("price"), item.get("extracted_price"))
        if listed_price is None or listed_price <= 0:
            continue

        delivery_fee, delivery_note = _parse_delivery_fee(item.get("delivery") or item.get("shipping"))
        effective_price = round(listed_price + (delivery_fee or 0.0), 2)

        raw_thumb = str(item.get("thumbnail") or "").strip()
        thumb_url: Optional[str] = None
        if raw_thumb:
            try:
                thumb_url = validate_competitor_url(raw_thumb)
            except ValueError:
                thumb_url = None

        merchant = str(item.get("source") or "Google Shopping").strip()[:80]
        snippet = str(item.get("snippet") or item.get("extensions") or "").strip()[:300]

        # Run AI matcher on top 6 candidates; fast deterministic matcher on remaining to stay within latency budget
        if idx < 6:
            match_cls, match_reason = await classify_competitor_match(
                product=product,
                competitor_name=title,
                brand=merchant,
                specifications=snippet,
                size_or_variant="",
            )
        else:
            match_cls, match_reason = _deterministic_match_classification(
                product=product,
                competitor_name=title,
                brand=merchant,
                specifications=snippet,
                size_or_variant="",
            )

        candidates.append(
            {
                "candidate_id": str(item.get("product_id") or f"gs-{product.id}-{idx}"),
                "title": title[:255],
                "marketplace_name": merchant,
                "product_url": safe_url,
                "thumbnail_url": thumb_url,
                "listed_price": listed_price,
                "delivery_fee": delivery_fee,
                "delivery_note": delivery_note,
                "effective_price": effective_price,
                "currency": currency,
                "specifications": snippet,
                "match_classification": match_cls,
                "match_reason": match_reason,
                "source_type": "authorized_api",
                "provider": "serpapi_google_shopping",
                "retrieved_at": retrieved_at,
            }
        )

    result = {
        "product_id": product.id,
        "query": query,
        "provider": "serpapi_google_shopping",
        "status": "ok",
        "available": True,
        "cached": False,
        "retrieved_at": retrieved_at,
        "candidates": candidates,
        "message": f"Found {len(candidates)} Google Shopping results for '{query}'."
        if candidates
        else f"No comparable Google Shopping results returned for '{query}'.",
    }
    _SEARCH_CACHE[product_id] = (now_ts, result)
    return result
