# StockMind AI — AI & Machine Learning Models

## 1. Demand Forecasting (`apps/api/app/ml/forecaster.py`)
- **Model**: `GradientBoostingRegressor` (with automatic fallback to `MovingAverageBaseline` when historical variance is insufficient).
- **Features**: `category_id`, `price`, `dow` (day of week), `is_weekend`, `lag_1`, `lag_7`, `roll_7`, `roll_14`.
- **Leakage Prevention**: All lag and rolling features are shifted (`shift(1)`) and evaluated on a strict **14-day chronological holdout** window.
- **Metrics**: Holdout **MAE**, **WAPE (%)**, and comparison against the 7-day moving average baseline MAE. Artifacts are saved via `joblib`.

## 2. Return-Risk Prediction (`apps/api/app/services/returns_service.py`)
- **Model**: `LogisticRegression` trained on product price, category, units sold, and historical return rate.
- **Honest Labelling**: Clearly marked `is_simulated=True` when trained on seeded demo store return data. Precision & recall are computed on a 30% stratified split.
- **Recommendations**: Generates non-destructive seller suggestions (fit guides, close-up fabric photos, care specs).

## 3. Return-Aware Replenishment (`apps/api/app/services/inventory_service.py`)
```text
reorder_without_returns = max(0, ceil(forecast_demand + safety_stock - current_stock - inbound_units))
recommended_reorder     = max(0, ceil(forecast_demand + safety_stock - current_stock - inbound_units - expected_resellable_returns))
```
Only **inspected, resellable** returns with `restocked_to_inventory = False` and `expected_resale_date <= today + lead_time_days` are counted, preventing double-counting and excluding damaged or late returns.
