# StockMind AI — 3-Minute Judge Demo Guide

> **Core Thesis**: *Stock what will sell. Not what will come back.*

## Pre-Demo Setup
- PostgreSQL 16 running (`stockmind` DB, 36 products, 60-day history)
- FastAPI running on `http://127.0.0.1:8000`
- React Vite running on `http://127.0.0.1:5173`
- Local dev quick-fill credentials appear on `/login` (`import.meta.env.DEV` only; hidden in production builds).

---

## 3-Minute Guided Walkthrough

| Time | Scene | Action | What to Point Out |
|---|---|---|---|
| **0:00 – 0:30** | **1. Storefront** | Open `http://127.0.0.1:5173/`, browse `/shop`, open *Jaipur Indigo Block-Print Kurta* (`docs/screenshots/01_storefront.png`). | Live PostgreSQL catalog, INR pricing, variant sizing, real-time stock count. |
| **0:30 – 1:00** | **2. Demo Order** | Add 2 units to cart, open `/cart`, complete Demo COD/UPI checkout at `/checkout`. | Atomic `SELECT ... FOR UPDATE` transaction + `idempotency_key` prevents duplicate orders & overselling. |
| **1:00 – 1:30** | **3. Seller OS & Sales Intel** | Sign in at `/login?role=seller`, open `/seller/orders` & `/seller/analytics` (`docs/screenshots/02_seller_overview.png`). | New order appears immediately; stock decreased by 2; Top 10, Bottom 10, category share, and Hadoop CSV/JSON importer. |
| **1:30 – 2:15** | **4. Demand Forecast & Return-Aware Reorder** | Open `/seller/forecasting` (`docs/screenshots/03_forecasting.png`), then `/seller/recommendations` (`docs/screenshots/04_recommendations.png`). | `GradientBoostingRegressor` 7-day forecast with 14-day holdout MAE/WAPE; What-If Simulator (`120` demand, `45` stock, `10` timely resellable returns → **`65` units** instead of `75`). |
| **2:15 – 3:00** | **5. StockMind Copilot** | Open `/seller/copilot` (`docs/screenshots/05_copilot.png`), click the mic or type: *"Which products should I restock next week?"* and switch to **हिन्दी** / **ಕನ್ನಡ**. | Grounded tool-calling (`openai/gpt-oss-120b` + 11 approved tools) returns exact DB numbers; push-to-talk uses Groq `whisper-large-v3-turbo`. |

---

## Fallback Demonstration (If External Voice/LLM API Is Unavailable)
If `GROQ_API_KEY` is rate-limited or offline during the live pitch:
1. **Text & Grounded Tool Router**: Type any question in English, Hindi, or Kannada in `/seller/copilot`. The backend automatically falls back to `grounded_local_router`, executing the exact same approved database tools and returning real store metrics.
2. **TTS Fallback**: If Hindi/Kannada OS voices are not installed on the demo laptop, Copilot displays the translated response text and an explicit notice (`Audio playback unavailable: no HI/KN voice installed in browser`).

## Phase 5 AI Commerce Demo Scenes
- **Customer Recommendations & Shopping Assistant**: On `/`, show *Recommended for You* (`docs/screenshots/p5_01_recommendations_home.png`) and ask the bottom-right **Shopping Assistant** *"Show me kurtas under ₹1,500"* (`docs/screenshots/p5_04_shopping_assistant.png`).
- **Returns & Exchanges**: Request a return/exchange from `/account/orders/:id` and resolve it in `/seller/returns` (`docs/screenshots/p5_02_returns_management.png`).
- **AI Pricing Advisor (`/seller/pricing`)**: Simulate a discount and approve a price update (`docs/screenshots/p5_03_pricing_advisor.png`).
- **AI Marketing Studio (`/seller/marketing`)**: Generate an inventory-aware clearance campaign and save the draft (`docs/screenshots/p5_05_marketing_studio.png`).
