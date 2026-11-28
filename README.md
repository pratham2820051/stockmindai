# StockMind AI

> **Stock what will sell. Not what will come back.**

StockMind AI is a unified, AI-powered e-commerce storefront and seller operating system built for Indian D2C fashion and lifestyle brands. It connects **historical sales analytics**, **7-day ML demand forecasting**, **return intelligence**, and **return-aware inventory optimization**, all accessible through a modern SaaS dashboard and a **multilingual voice & text copilot** (English, Hindi, Kannada).

## Key Capabilities
1. **Functional Customer Storefront & AI Recommendations**: Catalog search/filter/sort, hybrid AI recommendations (*Recommended for You*, *Trending*, *Similar Products*, *Complete the Look*, *Suggested Add-ons*), persistent cart, atomic demo checkout, and order tracking.
2. **Customer AI Shopping Assistant**: Floating customer-scoped chatbot (EN/HI/KN + voice) for budget search, comparisons, and order status with explicit Add-to-Cart confirmation.
3. **Complete Returns & Exchanges**: 14-day delivered-order return/exchange requests, seller approval/rejection, physical receipt, inspection-gated restocking, atomic exchange reservation, and mock refund tracking.
4. **Seller Operating System (`/seller`)**: Overview KPIs, product & SKU management, order management, and inventory health alerts.
5. **Product Sales Intelligence**: Top/Bottom 10 rankings, category revenue share, daily/weekly/monthly trends, customer repeat analytics, and Hadoop CSV/JSON importer.
6. **AI Demand Forecasting & Return Intelligence**: Chronological 7-day `GradientBoostingRegressor` forecasting + clearly labelled simulated `LogisticRegression` return-risk predictions.
7. **Smart Return-Aware Inventory Optimization & AI Pricing Advisor**: Return-aware replenishment + What-If Simulator, plus margin-aware Pricing Advisor with simulator and approval audit log.
8. **AI Marketing Studio & StockMind Seller Copilot**: Inventory-aware campaign generator (EN/HI/KN) + multilingual voice & text Seller Copilot.

## Quick Start (Local Development)

### Option A: Docker Compose
```bash
cp .env.example .env
docker compose up --build
```
- Storefront & Seller OS: `http://localhost:5173`
- FastAPI Docs: `http://localhost:8000/docs`

### Option B: Manual Local Setup
1. **Backend (`apps/api`)**:
   ```bash
   cd apps/api
   python -m venv .venv
   .venv\Scripts\activate  # or source .venv/bin/activate
   pip install -r requirements.txt
   alembic upgrade head
   python -m app.seed
   uvicorn app.main:app --reload --port 8000
   ```
2. **Frontend (`apps/web`)**:
   ```bash
   cd apps/web
   npm install
   npm run dev
   ```

## Demo & Verification
- **3-Minute Judge Walkthrough**: See [docs/DEMO.md](docs/DEMO.md) and captured screenshots in `docs/screenshots/`.
- **Implementation & Voice Support Status**: See [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md).
- **Local Dev Seed Accounts**: Defined in `apps/api/app/seed.py` (quick-fill buttons on `/login` are enabled only when `import.meta.env.DEV` is true, and hidden in production builds).

## Running Tests
```bash
cd apps/api
pytest -v
```

## Deployment
- **Frontend (`apps/web`)**: Deploy `dist/` to Vercel, Netlify, or Cloudflare Pages with `VITE_API_URL` pointing to the FastAPI origin.
- **Backend (`apps/api`)**: Deploy via `apps/api/Dockerfile` to Render, Railway, or Fly.io with managed PostgreSQL (`DATABASE_URL`).
