# StockMind AI — Database Schema (PostgreSQL 16)

Managed via SQLAlchemy 2.0 models (`apps/api/app/models/`) and Alembic (`apps/api/alembic/versions/`).

## Tables
- **Auth & Users**: `roles`, `users`, `addresses`
- **Catalog**: `categories`, `products` (unique `sku`, `slug`), `product_variants` (unique `sku`), `product_images`
- **Commerce**: `carts`, `cart_items`, `orders` (unique `order_number`, `idempotency_key`), `order_items`, `payments`, `inventory_movements`
- **Intelligence & Returns**: `returns`, `return_items` (`restocked_to_inventory` boolean prevents double-counting), `import_batches`, `sales_aggregates`, `forecast_runs`, `forecast_results`, `return_predictions`, `inventory_recommendations`
- **Copilot**: `assistant_conversations`, `assistant_messages`

All monetary columns use `Numeric(12, 2)` and timestamps use timezone-aware UTC (`DateTime(timezone=True)`).
