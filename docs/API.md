# StockMind AI — API Reference (`/api/v1`)

## Auth (`/auth`)
- `POST /auth/register` — Register customer account, returns JWT.
- `POST /auth/login` — Authenticate customer or seller, returns JWT.
- `GET /auth/me` — Current authenticated user profile.
- `GET /auth/addresses`, `POST /auth/addresses` — Manage saved shipping addresses.

## Catalog (`/catalog`)
- `GET /catalog/categories` — List categories.
- `GET /catalog/products` — Search, filter (`category`, `min_price`, `max_price`, `featured`), sort (`popular`, `price_asc`, `price_desc`, `newest`), paginate.
- `GET /catalog/products/{slug}` — Product details with images & variants.
- `POST /catalog/products` *(Seller)* — Create SKU.
- `PATCH /catalog/products/{product_id}` *(Seller)* — Edit price, stock, or active flag.

## Cart & Orders (`/cart`, `/orders`)
- `GET /cart`, `POST /cart/items`, `PATCH /cart/items/{id}`, `DELETE /cart/items/{id}` — Guest (`X-Cart-Session`) or authenticated cart.
- `POST /orders/checkout` — Atomic transactional checkout with `idempotency_key` & `FOR UPDATE` stock locking.
- `GET /orders/my`, `GET /orders/my/{id}` — Customer order history.
- `GET /orders/seller`, `PATCH /orders/seller/{id}/status` *(Seller)* — Order management.

## Seller Intelligence (`/seller`)
- `GET /seller/overview` — KPIs, 30d trends, category revenue, top products.
- `GET /seller/analytics/sales` — Top 10, Bottom 10, categories, trends, customer metrics.
- `POST /seller/analytics/import`, `GET /seller/analytics/imports` — Hadoop CSV/JSON importer.
- `GET /seller/forecasting`, `POST /seller/forecasting/run` — 7-day ML demand forecasts & MAE/WAPE.
- `GET /seller/returns`, `POST /seller/returns`, `POST /seller/returns/items/{id}/inspect`, `GET /seller/returns/predictions` — Return inspection & risk predictions.
- `GET /seller/inventory/recommendations`, `POST /seller/inventory/simulate` — Return-aware replenishment & What-If simulator.

## Copilot (`/copilot`)
- `POST /copilot/chat` *(Seller)* — Grounded multilingual (`en`, `hi`, `kn`) assistant.
- `POST /copilot/transcribe` *(Seller)* — Whisper audio transcription.
- `GET /copilot/conversations` *(Seller)* — Conversation history.
