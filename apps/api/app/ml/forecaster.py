from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Product
from app.models.commerce import Order, OrderItem
from app.models.intelligence import ForecastResult, ForecastRun

ARTIFACT_DIR = Path(__file__).resolve().parent / "artifacts"
ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)


def _build_daily_sales_df(db: Session, lookback_days: int = 90) -> pd.DataFrame:
    cutoff = datetime.now(timezone.utc) - timedelta(days=lookback_days)
    rows = (
        db.query(
            OrderItem.product_id,
            Order.created_at,
            OrderItem.quantity,
        )
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled", Order.created_at >= cutoff)
        .all()
    )
    if not rows:
        return pd.DataFrame(columns=["product_id", "sale_date", "units"])

    df = pd.DataFrame(
        [(r.product_id, r.created_at.date(), int(r.quantity)) for r in rows],
        columns=["product_id", "sale_date", "units"],
    )
    df = df.groupby(["product_id", "sale_date"], as_index=False)["units"].sum()
    return df


def _compute_wape(y_true: np.ndarray, y_pred: np.ndarray) -> float | None:
    denom = float(np.sum(np.abs(y_true)))
    if denom <= 0:
        return None
    return round(float(np.sum(np.abs(y_true - y_pred)) / denom) * 100.0, 2)


def run_demand_forecast(db: Session, horizon_days: int = 7) -> ForecastRun:
    products = db.query(Product).options(joinedload(Product.category)).filter(Product.is_active == True).all()
    sales_df = _build_daily_sales_df(db, lookback_days=90)

    today = datetime.now(timezone.utc).date()
    start_date = today - timedelta(days=60)
    date_range = pd.date_range(start_date, today - timedelta(days=1), freq="D").date

    # Build complete daily panel for chronological feature engineering (no future leakage)
    panel_rows: List[Dict[str, Any]] = []
    sales_map = {
        (int(row.product_id), row.sale_date): int(row.units)
        for row in sales_df.itertuples(index=False)
    }

    for p in products:
        for d in date_range:
            panel_rows.append(
                {
                    "product_id": p.id,
                    "category_id": p.category_id,
                    "price": float(p.price),
                    "sale_date": d,
                    "units": sales_map.get((p.id, d), 0),
                }
            )

    panel = pd.DataFrame(panel_rows)
    if panel.empty:
        run = ForecastRun(
            model_name="MovingAverageBaseline",
            model_version="v1.0-baseline",
            horizon_days=horizon_days,
            notes="No active products found.",
        )
        db.add(run)
        db.commit()
        return run

    panel = panel.sort_values(["product_id", "sale_date"]).reset_index(drop=True)
    panel["dow"] = pd.to_datetime(panel["sale_date"]).dt.dayofweek
    panel["is_weekend"] = (panel["dow"] >= 5).astype(int)
    panel["lag_1"] = panel.groupby("product_id")["units"].shift(1).fillna(0.0)
    panel["lag_7"] = panel.groupby("product_id")["units"].shift(7).fillna(0.0)
    panel["roll_7"] = (
        panel.groupby("product_id")["units"].transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean()).fillna(0.0)
    )
    panel["roll_14"] = (
        panel.groupby("product_id")["units"].transform(lambda s: s.shift(1).rolling(14, min_periods=1).mean()).fillna(0.0)
    )

    feature_cols = ["category_id", "price", "dow", "is_weekend", "lag_1", "lag_7", "roll_7", "roll_14"]

    # Chronological split: last 14 days held out for evaluation
    val_cutoff = today - timedelta(days=14)
    train_df = panel[panel["sale_date"] < val_cutoff]
    val_df = panel[panel["sale_date"] >= val_cutoff]

    total_nonzero = int((panel["units"] > 0).sum())
    use_ml = len(train_df) >= 100 and len(val_df) >= 30 and total_nonzero >= 20

    mae_val = None
    wape_val = None
    baseline_mae_val = None
    model = None

    if use_ml:
        model = GradientBoostingRegressor(n_estimators=80, max_depth=3, learning_rate=0.08, random_state=42)
        model.fit(train_df[feature_cols], train_df["units"])
        val_preds = np.clip(model.predict(val_df[feature_cols]), 0.0, None)
        baseline_preds = val_df["roll_7"].values

        mae_val = round(float(mean_absolute_error(val_df["units"], val_preds)), 3)
        baseline_mae_val = round(float(mean_absolute_error(val_df["units"], baseline_preds)), 3)
        wape_val = _compute_wape(val_df["units"].values, val_preds)

        # Refit on full 60-day history for forward 7-day prediction
        model.fit(panel[feature_cols], panel["units"])
        artifact_path = ARTIFACT_DIR / "demand_gbr_latest.joblib"
        joblib.dump({"model": model, "features": feature_cols, "trained_at": today.isoformat()}, artifact_path)

        model_name = "GradientBoostingRegressor (Chronological)"
        model_version = "v1.0-ml"
        notes = (
            f"Trained on {len(panel)} product-day rows with chronological 14-day holdout validation. "
            f"Model MAE={mae_val} vs 7-day Moving Average Baseline MAE={baseline_mae_val}."
        )
    else:
        model_name = "MovingAverageBaseline"
        model_version = "v1.0-baseline"
        notes = "Insufficient historical variance for tree model; using 7-day moving average baseline."

    run = ForecastRun(
        model_name=model_name,
        model_version=model_version,
        horizon_days=horizon_days,
        mae=mae_val,
        wape=wape_val,
        baseline_mae=baseline_mae_val,
        notes=notes,
    )
    db.add(run)
    db.flush()

    for p in products:
        p_hist = panel[panel["product_id"] == p.id].sort_values("sale_date")
        recent_units = p_hist["units"].values
        nonzero_days = int((recent_units > 0).sum())
        sufficiency = "sufficient" if nonzero_days >= 5 else "limited_history"

        daily_preds: List[Dict[str, Any]] = []
        rolling_window = list(recent_units[-14:].astype(float))

        for step in range(1, horizon_days + 1):
            fdate = today + timedelta(days=step)
            dow = fdate.weekday()
            is_wknd = 1 if dow >= 5 else 0
            lag_1 = rolling_window[-1] if rolling_window else 0.0
            lag_7 = rolling_window[-7] if len(rolling_window) >= 7 else float(np.mean(rolling_window) if rolling_window else 0.0)
            roll_7 = float(np.mean(rolling_window[-7:])) if rolling_window else 0.0
            roll_14 = float(np.mean(rolling_window[-14:])) if rolling_window else 0.0

            if use_ml and model is not None and sufficiency == "sufficient":
                X_step = pd.DataFrame(
                    [[p.category_id, float(p.price), dow, is_wknd, lag_1, lag_7, roll_7, roll_14]],
                    columns=feature_cols,
                )
                pred_u = float(max(0.0, model.predict(X_step)[0]))
            else:
                pred_u = max(0.0, roll_7)

            pred_rounded = round(pred_u, 2)
            daily_preds.append({"date": fdate.isoformat(), "predicted_units": pred_rounded})
            rolling_window.append(pred_u)

        total_forecast = round(sum(d["predicted_units"] for d in daily_preds), 1)
        avg_7 = round(float(np.mean(recent_units[-7:])) if len(recent_units) else 0.0, 2)
        explanation = (
            f"7-day avg daily sales: {avg_7} units/day ({nonzero_days} active sales days in last 60d). "
            f"Model: {model_name}."
        )
        db.add(
            ForecastResult(
                run_id=run.id,
                product_id=p.id,
                forecast_units=total_forecast,
                daily_breakdown_json=daily_preds,
                data_sufficiency=sufficiency,
                explanation=explanation,
            )
        )

    db.commit()
    db.refresh(run)
    return run
