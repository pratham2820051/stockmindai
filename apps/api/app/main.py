import time
from collections import defaultdict
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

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

# Lightweight in-memory rate limiter (120 requests/min per IP)
_rate_buckets: dict[str, list[float]] = defaultdict(list)


@app.middleware("http")
async def basic_rate_limit(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    bucket = [t for t in _rate_buckets[client_ip] if now - t < 60.0]
    if len(bucket) >= 240:
        return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Please retry shortly."})
    bucket.append(now)
    _rate_buckets[client_ip] = bucket
    return await call_next(request)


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
