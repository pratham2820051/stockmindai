import logging
import time
from collections import defaultdict
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("stockmind.api")

from app.api.routes import (
    auth,
    cart,
    catalog,
    copilot,
    marketing,
    orders,
    pricing,
    recommendations,
    returns_exchanges,
    seller,
    shopping_assistant,
)
from app.core.config import get_settings

settings = get_settings()

app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="StockMind AI — Unified E-Commerce & Return-Aware Seller Operating System",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Lightweight in-memory rate limiter (240/min general, 60/min on auth & AI endpoints)
_rate_buckets: dict[str, list[float]] = defaultdict(list)


@app.middleware("http")
async def basic_rate_limit(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    path = request.url.path
    is_sensitive = any(seg in path for seg in ("/auth/", "/copilot/", "/shopping-assistant/", "/marketing/"))
    limit = 60 if is_sensitive else 240
    bucket_key = f"{client_ip}:{'sensitive' if is_sensitive else 'general'}"
    now = time.time()
    bucket = [t for t in _rate_buckets[bucket_key] if now - t < 60.0]
    if len(bucket) >= limit:
        logger.warning("Rate limit exceeded ip=%s path=%s", client_ip, path)
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please retry shortly."})
    bucket.append(now)
    _rate_buckets[bucket_key] = bucket
    response = await call_next(request)
    logger.info("method=%s path=%s status=%s", request.method, path, response.status_code)
    return response


@app.get("/")
def root_status():
    return {"status": "ok", "service": "stockmind-api", "health": "/health", "docs": "/docs"}


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "stockmind-api"}


app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
app.include_router(catalog.router, prefix=settings.API_V1_PREFIX)
app.include_router(cart.router, prefix=settings.API_V1_PREFIX)
app.include_router(orders.router, prefix=settings.API_V1_PREFIX)
app.include_router(seller.router, prefix=settings.API_V1_PREFIX)
app.include_router(copilot.router, prefix=settings.API_V1_PREFIX)
app.include_router(recommendations.router, prefix=settings.API_V1_PREFIX)
app.include_router(returns_exchanges.router, prefix=settings.API_V1_PREFIX)
app.include_router(pricing.router, prefix=settings.API_V1_PREFIX)
app.include_router(shopping_assistant.router, prefix=settings.API_V1_PREFIX)
app.include_router(marketing.router, prefix=settings.API_V1_PREFIX)
