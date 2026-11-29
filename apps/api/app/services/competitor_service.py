import ipaddress
import json
import logging
import statistics
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.models.catalog import Product
from app.models.competitor import CompetitorListing
from app.services.pricing_service import _round_price, analyze_product_pricing

logger = logging.getLogger("stockmind.competitor")

ALLOWED_MATCH_CLASSES = ("exact_match", "close_alternative", "broadly_similar", "not_comparable")
ALLOWED_MATCH_STATUSES = ("proposed", "confirmed", "rejected")
STALE_AFTER_DAYS = 7


class CompetitorProvider:
    """Abstract provider interface for authorized competitor price integrations."""

    source_type: str = "manual"

    def status(self) -> Dict[str, Any]:
        raise NotImplementedError


class AuthorizedMarketplaceProvider(CompetitorProvider):
    """Placeholder for future authorized/licensed marketplace APIs (no unauthorized scraping)."""

    source_type = "authorized_api"

    def status(self) -> Dict[str, Any]:
        return {
            "available": False,
            "provider": "none_configured",
            "message": "Live competitor prices are not available. Add verified competitor listings to compare.",
        }


def validate_competitor_url(url: str) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Competitor URL must be a valid http:// or https:// web address.")

    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise ValueError("Local or internal URLs are not permitted.")

    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Private or loopback IP addresses are not permitted.")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise
        # Hostname (not an IP literal) — allowed after local/private checks

    return cleaned[:1000]


def _deterministic_match_classification(
    product: Product,
    competitor_name: str,
    brand: str,
    specifications: str,
    size_or_variant: str,
) -> tuple[str, str]:
    p_tokens = set(
        w.lower()
        for w in f"{product.name} {product.description}".split()
        if len(w) > 2
    )
    c_tokens = set(
        w.lower()
        for w in f"{competitor_name} {brand} {specifications} {size_or_variant}".split()
        if len(w) > 2
    )
    overlap = p_tokens & c_tokens
    ratio = len(overlap) / max(1, min(len(p_tokens), len(c_tokens)))

    if ratio >= 0.55 and len(overlap) >= 3:
        return (
            "exact_match",
            f"Strong attribute overlap ({', '.join(sorted(list(overlap))[:4])}). Please review and confirm.",
        )
    if ratio >= 0.25 and len(overlap) >= 2:
        return (
            "close_alternative",
            f"Shares key category/material attributes ({', '.join(sorted(list(overlap))[:4])}).",
        )
    if len(overlap) >= 1:
        return (
            "broadly_similar",
            f"Limited attribute overlap ({', '.join(sorted(list(overlap))[:3])}); treat as reference only.",
        )
    return (
        "not_comparable",
        "Low attribute overlap with your product. Excluded from median market calculations unless confirmed.",
    )


async def classify_competitor_match(
    product: Product,
    competitor_name: str,
    brand: str,
    specifications: str,
    size_or_variant: str,
) -> tuple[str, str]:
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return _deterministic_match_classification(product, competitor_name, brand, specifications, size_or_variant)

    prompt_payload = {
        "seller_product": {
            "name": product.name,
            "category": product.category.name if product.category else "",
            "description": product.description[:300],
        },
        "competitor_listing": {
            "name": competitor_name,
            "brand": brand,
            "specifications": specifications[:300],
            "size_or_variant": size_or_variant,
        },
    }
    try:
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {settings.GROQ_API_KEY}"},
                json={
                    "model": settings.GROQ_LLM_MODEL,
                    "response_format": {"type": "json_object"},
                    "temperature": 0.1,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You classify how comparable a competitor retail listing is to a seller's product. "
                                "Never treat a loosely similar item as an exact_match. Never invent prices or URLs. "
                                "Return JSON with keys: classification ('exact_match'|'close_alternative'|'broadly_similar'|'not_comparable') "
                                "and reason (concise 1-sentence explanation)."
                            ),
                        },
                        {"role": "user", "content": json.dumps(prompt_payload)},
                    ],
                },
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json()["choices"][0]["message"]["content"])
            cls = str(parsed.get("classification", "close_alternative"))
            reason = str(parsed.get("reason", "")).strip()[:300]
            if cls in ALLOWED_MATCH_CLASSES and reason:
                return cls, reason
    except Exception as exc:
        logger.warning("AI match classification fallback triggered: %s", exc)

    return _deterministic_match_classification(product, competitor_name, brand, specifications, size_or_variant)


def _is_listing_stale(last_verified_at: datetime) -> bool:
    dt = last_verified_at if last_verified_at.tzinfo else last_verified_at.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - dt) > timedelta(days=STALE_AFTER_DAYS)


def serialize_competitor_listing(row: CompetitorListing) -> Dict[str, Any]:
    stale = _is_listing_stale(row.last_verified_at)
    return {
        "id": row.id,
        "product_id": row.product_id,
        "marketplace_name": row.marketplace_name,
        "competitor_product_name": row.competitor_product_name,
        "product_url": row.product_url,
        "listed_price": float(row.listed_price),
        "delivery_fee": float(row.delivery_fee),
        "effective_price": float(row.effective_price),
        "currency": row.currency,
        "brand": row.brand,
        "specifications": row.specifications,
        "size_or_variant": row.size_or_variant,
        "image_url": row.image_url or None,
        "source_type": row.source_type,
        "verification_status": "stale" if stale else row.verification_status,
        "is_stale": stale,
        "match_classification": row.match_classification,
        "match_status": row.match_status,
        "match_reason": row.match_reason,
        "last_verified_at": row.last_verified_at.isoformat(),
    }


def compute_market_summary(
    listings: List[CompetitorListing],
    seller_current_price: float,
) -> Dict[str, Any]:
    # Comparable listings: INR, not rejected, and either exact_match or close_alternative (or confirmed broadly_similar)
    comparable = [
        l
        for l in listings
        if l.currency.upper() == "INR"
        and l.match_status != "rejected"
        and (
            l.match_classification in ("exact_match", "close_alternative")
            or (l.match_classification == "broadly_similar" and l.match_status == "confirmed")
        )
    ]
    non_inr_count = sum(1 for l in listings if l.currency.upper() != "INR")

    if not comparable:
        return {
            "comparable_count": 0,
            "total_listings_count": len(listings),
            "lowest_price": None,
            "highest_price": None,
            "median_price": None,
            "seller_diff_from_median": None,
            "seller_diff_pct": None,
            "latest_verified_at": None,
            "has_stale_data": any(_is_listing_stale(l.last_verified_at) for l in listings),
            "non_inr_excluded": non_inr_count,
            "sufficient_data": False,
        }

    prices = [float(l.effective_price) for l in comparable]
    lowest = round(min(prices), 2)
    highest = round(max(prices), 2)
    median_p = round(float(statistics.median(prices)), 2)
    diff = round(seller_current_price - median_p, 2)
    diff_pct = round((diff / median_p) * 100.0, 1) if median_p > 0 else 0.0
    latest_dt = max(l.last_verified_at for l in comparable)
    has_stale = any(_is_listing_stale(l.last_verified_at) for l in comparable)

    return {
        "comparable_count": len(comparable),
        "total_listings_count": len(listings),
        "lowest_price": lowest,
        "highest_price": highest,
        "median_price": median_p,
        "seller_diff_from_median": diff,
        "seller_diff_pct": diff_pct,
        "latest_verified_at": latest_dt.isoformat(),
        "has_stale_data": has_stale,
        "non_inr_excluded": non_inr_count,
        "sufficient_data": len(comparable) >= 1,
    }


def compute_competitive_recommendation(
    pricing_item: Dict[str, Any],
    market_summary: Dict[str, Any],
    min_margin_pct: float = 25.0,
) -> Dict[str, Any]:
    price = float(pricing_item["current_price"])
    cost = pricing_item.get("cost_price")
    has_cost = cost is not None and float(cost) > 0
    min_profitable_price = _round_price(float(cost) / (1.0 - min_margin_pct / 100.0)) if has_cost else None

    if not market_summary.get("sufficient_data") or market_summary.get("median_price") is None:
        return {
            "decision": "Insufficient Market Data",
            "fallback_internal_action": pricing_item["recommended_action"],
            "suggested_min_price": pricing_item["suggested_min_price"],
            "suggested_max_price": pricing_item["suggested_max_price"],
            "min_profitable_price": min_profitable_price,
            "below_margin_floor_warning": False,
            "explanation": (
                f"No comparable competitor listings are recorded yet, so StockMind is using internal store rules: "
                f"{pricing_item['explanation']}"
            ),
        }

    median_p = float(market_summary["median_price"])
    diff_pct = float(market_summary["seller_diff_pct"] or 0.0)
    velocity = int(pricing_item.get("sales_velocity") or 0)
    stock = int(pricing_item.get("stock_quantity") or 0)

    # Combine market position + internal margin floor + inventory/sales
    if diff_pct <= -8.0 and (velocity >= 10 or stock <= 25):
        decision = "Consider Increasing Price"
        raw_min = price
        raw_max = _round_price(min(median_p, price * 1.12))
        explanation = (
            f"Comparable listings have a median price of ₹{median_p:,.0f}, which is higher than your current price "
            f"(₹{price:,.0f}). You have room to test a modest price increase while staying competitive."
        )
    elif diff_pct >= 8.0 and stock > 20:
        target_mid = _round_price((price + median_p) / 2.0)
        if min_profitable_price is not None and target_mid < min_profitable_price:
            decision = "Keep Current Price"
            raw_min = max(min_profitable_price, price)
            raw_max = max(min_profitable_price, price)
            explanation = (
                f"Comparable listings have a median price of ₹{median_p:,.0f}, below your ₹{price:,.0f} price. "
                f"However, your minimum profitable floor ({min_margin_pct:.0f}% margin) is ₹{min_profitable_price:,.0f}, "
                "so StockMind does not recommend cutting below profitable margin."
            )
        else:
            decision = "Consider Reducing Price"
            raw_min = max(min_profitable_price or 1.0, _round_price(median_p))
            raw_max = price
            explanation = (
                f"Your price (₹{price:,.0f}) is {abs(diff_pct):.1f}% above the comparable market median (₹{median_p:,.0f}) "
                f"with {stock} units in stock. Testing a smaller gap toward ₹{raw_min:,.0f} may improve competitiveness."
            )
    else:
        decision = "Keep Current Price"
        raw_min = max(min_profitable_price or 1.0, _round_price(min(price, median_p * 0.97)))
        raw_max = _round_price(max(price, median_p * 1.03))
        explanation = (
            f"Your current price (₹{price:,.0f}) is closely aligned with the comparable market median (₹{median_p:,.0f}). "
            "Maintaining your price protects margin and positioning."
        )

    if market_summary.get("comparable_count", 0) < 2:
        explanation += " Note: Only 1 comparable listing is recorded; add 2+ listings for stronger market confidence."
    if market_summary.get("has_stale_data"):
        explanation += " Warning: One or more competitor prices are older than 7 days and may be stale."

    return {
        "decision": decision,
        "fallback_internal_action": pricing_item["recommended_action"],
        "suggested_min_price": min(raw_min, raw_max),
        "suggested_max_price": max(raw_min, raw_max),
        "min_profitable_price": min_profitable_price,
        "below_margin_floor_warning": bool(min_profitable_price is not None and min(raw_min, raw_max) < min_profitable_price),
        "explanation": explanation,
    }


def get_product_competitive_pricing(db: Session, product_id: int) -> Optional[Dict[str, Any]]:
    from app.services.competitor_extract_service import infer_product_domain_and_query

    pricing_items = analyze_product_pricing(db)
    item = next((i for i in pricing_items if i["product_id"] == product_id), None)
    if not item:
        return None

    prod_obj = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )
    inferred = infer_product_domain_and_query(prod_obj) if prod_obj else {"inferred_category": "", "search_query": f"{item['name']} India"}

    listings = (
        db.query(CompetitorListing)
        .filter(CompetitorListing.product_id == product_id)
        .order_by(desc(CompetitorListing.last_verified_at))
        .all()
    )
    market_summary = compute_market_summary(listings, float(item["current_price"]))
    combined_rec = compute_competitive_recommendation(item, market_summary)
    provider_status = AuthorizedMarketplaceProvider().status()

    return {
        "product": item,
        "inferred_category": inferred["inferred_category"],
        "suggested_search_query": inferred["search_query"],
        "listings": [serialize_competitor_listing(l) for l in listings],
        "market_summary": market_summary,
        "combined_recommendation": combined_rec,
        "live_provider_status": provider_status,
    }
