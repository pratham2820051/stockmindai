import html
import ipaddress
import json
import logging
import re
import socket
from typing import Any, Dict, List, Optional
from urllib.parse import urljoin, urlparse

import httpx

from app.models.catalog import Product

logger = logging.getLogger("stockmind.competitor_extract")

MAX_RESPONSE_BYTES = 512 * 1024  # 512 KB cap
MAX_REDIRECT_HOPS = 3

ALLOWED_RETAIL_DOMAINS = (
    "amazon.in",
    "amazon.com",
    "flipkart.com",
    "myntra.com",
    "ajio.com",
    "nykaa.com",
    "tatacliq.com",
    "croma.com",
    "reliancedigital.in",
    "meesho.com",
    "jiomart.com",
    "realme.com",
    "boat-lifestyle.com",
    "fabindia.com",
    "bewakoof.com",
    "snapdeal.com",
    "shoppersstop.com",
)

_CAPTCHA_MARKERS = (
    "captcha",
    "verify you are human",
    "robot check",
    "access denied",
    "cloudflare",
    "turnstile",
    "recaptcha",
    "hcaptcha",
    "bot detection",
)

_JSON_LD_RE = re.compile(
    r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
    re.IGNORECASE | re.DOTALL,
)
_META_TAG_RE = re.compile(r"<meta\s+([^>]+)>", re.IGNORECASE)
_ATTR_RE = re.compile(r'([a-zA-Z0-9_:-]+)\s*=\s*["\']([^"\']*)["\']')
_TITLE_RE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)


def infer_product_domain_and_query(product: Product) -> Dict[str, str]:
    """Infer true product category & clean Google Shopping query without blindly trusting DB category."""
    name = (product.name or "").strip()
    desc = (product.description or "").strip()
    combined = f"{name} {desc}".lower()

    # Detect electronics / audio even if DB category was mislabeled
    if any(k in combined for k in ("buds", "earbuds", "earphone", "tws", "headphone", "airpods")):
        brand = next((b for b in ("realme", "boat", "oneplus", "samsung", "apple", "sony", "jbl", "noise") if b in combined), "")
        q = f"{brand} wireless earbuds India".strip() if brand else f"{name} wireless earbuds India"
        return {"inferred_category": "Electronics & Audio", "search_query": q}

    if any(k in combined for k in ("smartwatch", "watch", "fitness band")):
        return {"inferred_category": "Electronics & Wearables", "search_query": f"{name} smartwatch India"}

    if any(k in combined for k in ("shirt", "kurta", "saree", "denim", "jeans", "trouser", "chino", "stole", "tote", "loafers", "kolhapuri")):
        db_cat = product.category.name if product.category else ""
        return {"inferred_category": db_cat or "Fashion & Lifestyle", "search_query": f"{name} India"}

    db_cat = product.category.name if product.category else ""
    q = f"{name} {db_cat} India".strip() if db_cat and db_cat.lower() not in name.lower() else f"{name} India"
    return {"inferred_category": db_cat or "General Retail", "search_query": q[:180]}


def detect_marketplace_from_url(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    if "amazon." in host:
        return "Amazon"
    if "flipkart." in host:
        return "Flipkart"
    if "myntra." in host:
        return "Myntra"
    if "ajio." in host:
        return "Ajio"
    if "nykaa." in host:
        return "Nykaa"
    if "tatacliq." in host:
        return "Tata CLiQ"
    if "croma." in host:
        return "Croma"
    if "reliancedigital." in host:
        return "Reliance Digital"
    if "meesho." in host:
        return "Meesho"
    if "realme." in host:
        return "Realme"
    return host.replace("www.", "").split(".")[0].title() or "Retailer"


def validate_safe_public_url(url: str, extra_allowed_domains: tuple[str, ...] = ()) -> str:
    cleaned = (url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL must start with http:// or https://")

    host = (parsed.hostname or "").lower()
    if not host or host in ("localhost", "localhost.localdomain") or host.endswith(".local") or host.endswith(".internal"):
        raise ValueError("Local or internal hostnames are not permitted.")

    # Check IP literal
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ValueError("Private or loopback IP addresses are not permitted.")
    except ValueError as exc:
        if "not permitted" in str(exc):
            raise
        # Resolve hostname DNS to block private-IP / rebinding targets
        try:
            infos = socket.getaddrinfo(host, None)
            for info in infos:
                resolved_ip = ipaddress.ip_address(info[4][0])
                if (
                    resolved_ip.is_private
                    or resolved_ip.is_loopback
                    or resolved_ip.is_link_local
                    or resolved_ip.is_reserved
                    or resolved_ip.is_multicast
                ):
                    raise ValueError("URL resolves to a private or restricted IP address.")
        except socket.gaierror:
            # Host may not resolve in offline test environments; domain allowlist still applies
            pass

    allowed = ALLOWED_RETAIL_DOMAINS + extra_allowed_domains
    if not any(host == d or host.endswith(f".{d}") for d in allowed):
        raise ValueError(
            f"Domain '{host}' is not in the permitted retailer allowlist. You can still enter the price manually."
        )

    return cleaned[:1000]


def _extract_product_from_jsonld(raw_html: str) -> Dict[str, Any]:
    for match in _JSON_LD_RE.findall(raw_html):
        try:
            data = json.loads(match.strip())
        except Exception:
            continue

        nodes: List[Dict[str, Any]] = []
        if isinstance(data, dict):
            if "@graph" in data and isinstance(data["@graph"], list):
                nodes.extend(n for n in data["@graph"] if isinstance(n, dict))
            else:
                nodes.append(data)
        elif isinstance(data, list):
            nodes.extend(n for n in data if isinstance(n, dict))

        for node in nodes:
            node_type = str(node.get("@type") or "").lower()
            if "product" not in node_type:
                continue

            offers = node.get("offers")
            if isinstance(offers, list):
                offers = offers[0] if offers else {}
            if not isinstance(offers, dict):
                offers = {}

            raw_price = offers.get("price") or offers.get("lowPrice")
            price_val: Optional[float] = None
            if raw_price is not None:
                try:
                    price_val = round(float(str(raw_price).replace(",", "").strip()), 2)
                except ValueError:
                    price_val = None

            brand_raw = node.get("brand")
            brand = brand_raw.get("name", "") if isinstance(brand_raw, dict) else str(brand_raw or "")

            img_raw = node.get("image")
            image_url = None
            if isinstance(img_raw, list) and img_raw:
                image_url = str(img_raw[0])
            elif isinstance(img_raw, dict):
                image_url = str(img_raw.get("url") or "")
            elif isinstance(img_raw, str):
                image_url = img_raw

            return {
                "title": html.unescape(str(node.get("name") or "")).strip()[:255],
                "listed_price": price_val if price_val and price_val > 0 else None,
                "currency": str(offers.get("priceCurrency") or "INR").upper()[:8],
                "image_url": image_url.strip() if image_url and image_url.startswith(("http://", "https://")) else None,
                "brand": html.unescape(brand).strip()[:120],
                "specifications": html.unescape(str(node.get("description") or "")).strip()[:400],
                "extraction_method": "schema_org_jsonld",
            }
    return {}


def _extract_from_opengraph(raw_html: str) -> Dict[str, Any]:
    meta_map: Dict[str, str] = {}
    for attrs_str in _META_TAG_RE.findall(raw_html):
        attrs = {k.lower(): v for k, v in _ATTR_RE.findall(attrs_str)}
        key = attrs.get("property") or attrs.get("name") or ""
        val = attrs.get("content") or ""
        if key and val:
            meta_map[key.lower()] = html.unescape(val).strip()

    title = meta_map.get("og:title") or ""
    if not title:
        t_match = _TITLE_RE.search(raw_html)
        if t_match:
            title = html.unescape(t_match.group(1)).strip()

    price_val: Optional[float] = None
    for pkey in ("product:price:amount", "og:price:amount"):
        if pkey in meta_map:
            try:
                price_val = round(float(meta_map[pkey].replace(",", "")), 2)
                break
            except ValueError:
                pass

    img = meta_map.get("og:image")
    return {
        "title": title[:255],
        "listed_price": price_val if price_val and price_val > 0 else None,
        "currency": meta_map.get("product:price:currency", "INR").upper()[:8],
        "image_url": img if img and img.startswith(("http://", "https://")) else None,
        "brand": meta_map.get("product:brand", "")[:120],
        "specifications": meta_map.get("og:description", "")[:400],
        "extraction_method": "opengraph_meta",
    }


async def inspect_competitor_url(
    url: str,
    extra_allowed_domains: tuple[str, ...] = (),
) -> Dict[str, Any]:
    safe_url = validate_safe_public_url(url, extra_allowed_domains=extra_allowed_domains)
    marketplace = detect_marketplace_from_url(safe_url)

    current_url = safe_url
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=False) as client:
            resp = None
            for _hop in range(MAX_REDIRECT_HOPS + 1):
                resp = await client.get(
                    current_url,
                    headers={
                        "User-Agent": "StockMindAI-PriceCheck/1.0 (+https://stockmindai.learnmuse4.workers.dev)",
                        "Accept": "text/html,application/xhtml+xml",
                    },
                )
                if resp.status_code in (301, 302, 303, 307, 308):
                    loc = resp.headers.get("location")
                    if not loc:
                        break
                    next_url = urljoin(current_url, loc)
                    # Re-validate every redirect target against SSRF & allowlist!
                    current_url = validate_safe_public_url(next_url, extra_allowed_domains=extra_allowed_domains)
                    marketplace = detect_marketplace_from_url(current_url)
                    continue
                break

            if resp is None:
                raise ValueError("No response received")

            # Respect access restrictions / anti-bot gates without bypassing
            if resp.status_code in (401, 403, 429):
                return {
                    "status": "extraction_unavailable",
                    "marketplace_name": marketplace,
                    "product_url": current_url,
                    "manual_price_required": True,
                    "message": f"{marketplace} restricted automated metadata access (HTTP {resp.status_code}). Please enter the listed price manually.",
                }

            resp.raise_for_status()
            raw_bytes = resp.content[:MAX_RESPONSE_BYTES]
            body_text = raw_bytes.decode("utf-8", errors="ignore")
            low_body = body_text[:8000].lower()

            if any(marker in low_body for marker in _CAPTCHA_MARKERS):
                return {
                    "status": "extraction_unavailable",
                    "marketplace_name": marketplace,
                    "product_url": current_url,
                    "manual_price_required": True,
                    "message": f"{marketplace} returned a verification/anti-bot page. StockMind respects access controls—please enter the price manually.",
                }

            extracted = _extract_product_from_jsonld(body_text)
            if not extracted.get("title") and not extracted.get("listed_price"):
                extracted = _extract_from_opengraph(body_text)

            if not extracted.get("title") and not extracted.get("listed_price"):
                return {
                    "status": "extraction_unavailable",
                    "marketplace_name": marketplace,
                    "product_url": current_url,
                    "manual_price_required": True,
                    "message": f"No structured product metadata found on {marketplace}. Please enter the title and price manually.",
                }

            return {
                "status": "ok",
                "marketplace_name": marketplace,
                "product_url": current_url,
                "title": extracted.get("title") or "",
                "listed_price": extracted.get("listed_price"),
                "currency": extracted.get("currency") or "INR",
                "image_url": extracted.get("image_url"),
                "brand": extracted.get("brand") or "",
                "specifications": extracted.get("specifications") or "",
                "source_type": "url_metadata",
                "extraction_method": extracted.get("extraction_method"),
                "manual_price_required": extracted.get("listed_price") is None,
                "message": (
                    "Extracted product metadata from page."
                    if extracted.get("listed_price") is not None
                    else "Extracted product title, but price was not found in metadata—please enter the price manually."
                ),
            }
    except ValueError:
        raise
    except Exception as exc:
        logger.warning("URL metadata inspection failed for %s: %s", safe_url, exc)
        return {
            "status": "extraction_unavailable",
            "marketplace_name": marketplace,
            "product_url": current_url,
            "manual_price_required": True,
            "message": f"Could not retrieve metadata from {marketplace}. Please enter the price manually.",
        }
