# StockMind AI — Architecture

## Monorepo Layout
- `apps/web/`: React 18 + TypeScript + Vite + Tailwind CSS v4 + TanStack Query + Recharts + i18next.
- `apps/api/`: FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 + scikit-learn + Argon2/JWT.
- `data/`: Sample Hadoop MapReduce/Hive aggregate export (`hadoop_sales_sample.csv`).
- `docs/`: System, API, Database, AI Models, Voice Assistant, Demo, and Status documentation.

## Request & Transaction Flow
1. **Storefront -> Checkout**: React sends `POST /api/v1/orders/checkout` with an `idempotency_key`. FastAPI acquires `SELECT ... FOR UPDATE` row locks on `products` and `product_variants` in deterministic ID order, validates stock, computes totals server-side, deducts stock, records `inventory_movements`, and commits atomically.
2. **Seller Intelligence**: Dedicated service modules (`analytics_service.py`, `forecaster.py`, `returns_service.py`, `inventory_service.py`) compute metrics from PostgreSQL.
3. **StockMind Copilot**: Accepts text or audio (`MediaRecorder` -> `/copilot/transcribe` via Groq Whisper). Intent is routed via LLM tool-calling (when `GROQ_API_KEY` or `OPENAI_API_KEY` is set) or the deterministic grounded local router to 11 approved read-only tools—never unrestricted SQL.
