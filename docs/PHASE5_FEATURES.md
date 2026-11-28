# StockMind AI — Phase 5: AI Commerce Expansion

## 1. Customer AI Product Recommendations
- **Engine**: `apps/api/app/services/recommendation_service.py`
- **Signals**: Hybrid deterministic ranking combining co-purchase order patterns, customer's own `customer_events` (`view`, `cart_add`, `purchase`), purchase history, category & price-band similarity, popularity, and live `stock_quantity > 0`.
- **UI**: `RecommendationStrip` integrated into [HomePage.tsx](file:///f:/projects/kartai/apps/web/src/pages/HomePage.tsx), [ProductDetailPage.tsx](file:///f:/projects/kartai/apps/web/src/pages/ProductDetailPage.tsx), and [CartPage.tsx](file:///f:/projects/kartai/apps/web/src/pages/CartPage.tsx).
- **Screenshot**: `docs/screenshots/p5_01_recommendations_home.png`

## 2. Complete Returns & Exchanges Management
- **Service & Routes**: `apps/api/app/services/returns_exchange_service.py`, `apps/api/app/api/routes/returns_exchanges.py`
- **Customer Workflow**: Eligible delivered orders within the 14-day demo window can submit a Return or Exchange from `/account/orders/:id` with reason, notes, optional image URLs, and replacement selection.
- **Seller Workflow & Inventory Safety**: `/seller/returns` supports Approve / Reject (with reason), Mark Received, and Inspect & Resolve. Requested and approved returns **never** increase stock; only physically received, inspected, and explicitly `resellable` items increment stock once (`restocked_to_inventory` guard). Exchanges atomically reserve replacement inventory via `SELECT ... FOR UPDATE`. Refunds use a clearly labelled `mock_refunded` flow.
- **Screenshot**: `docs/screenshots/p5_02_returns_management.png`

## 3. AI Pricing Advisor
- **Service & Routes**: `apps/api/app/services/pricing_service.py`, `apps/api/app/api/routes/pricing.py`
- **Capabilities**: Computes gross margin, sales velocity, stock, 7-day forecast, and simulated return risk to suggest transparent pricing actions (`avoid_discount_low_stock`, `clearance_promotion`, `consider_price_increase`, `maintain_current_price`). Includes an interactive Pricing Simulator (estimates) and explicit seller approval logged to `price_change_logs`.
- **Screenshot**: `docs/screenshots/p5_03_pricing_advisor.png`

## 4. Customer AI Shopping Assistant
- **Service & Routes**: `apps/api/app/services/shopping_assistant_service.py`, `apps/api/app/api/routes/shopping_assistant.py`
- **Isolation**: Strictly customer-scoped (`shopping_conversations`, `shopping_messages`), separated from Seller Copilot. Never exposes seller costs, seller revenue, forecasts, or other customers' orders.
- **UI**: Floating `ShoppingAssistantWidget` in `StorefrontLayout` supporting English, Hindi, and Kannada, microphone push-to-talk, and suggested product cards requiring explicit user click on **Add to Cart**.
- **Screenshot**: `docs/screenshots/p5_04_shopping_assistant.png`

## 5. AI Marketing Campaign Generator
- **Service & Routes**: `apps/api/app/services/marketing_service.py`, `apps/api/app/api/routes/marketing.py`
- **Capabilities**: Inventory-aware campaign suggestions (slow-moving clearance vs. best-selling social promo, excluding out-of-stock SKUs), 7 campaign types in EN/HI/KN, editable draft/saved/published_manual library, copy-to-clipboard, duplicate, and promotional card template using real product images.
- **Screenshot**: `docs/screenshots/p5_05_marketing_studio.png`
