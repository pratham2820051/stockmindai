from datetime import date
from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.ml.forecaster import run_demand_forecast
from app.models.catalog import Product
from app.models.intelligence import ForecastResult, ForecastRun, ImportBatch
from app.models.user import User
from app.services.analytics_service import (
    get_bottom_products,
    get_category_performance,
    get_customer_analytics,
    get_overview_metrics,
    get_sales_trends,
    get_top_products,
    import_hadoop_sales_data,
)
from app.services.inventory_service import (
    calculate_replenishment,
    generate_inventory_recommendations,
    get_product_stock_plan,
)
from app.services.returns_service import (
    create_return_request,
    get_return_analytics,
    inspect_return_item,
    list_returns,
    train_and_predict_return_risk,
)

router = APIRouter(prefix="/seller", tags=["seller-intelligence"])


class SimulationRequest(BaseModel):
    forecast_demand: float = Field(ge=0)
    current_stock: int = Field(ge=0)
    safety_stock: int = Field(ge=0, default=10)
    lead_time_days: int = Field(ge=1, default=7)
    inbound_units: int = Field(ge=0, default=0)
    expected_resellable_returns: int = Field(ge=0, default=0)


class ReturnCreatePayload(BaseModel):
    order_id: int
    product_id: int
    quantity: int = Field(ge=1)
    reason: str = Field(min_length=3, max_length=120)
    notes: str = ""


class ReturnInspectPayload(BaseModel):
    condition: str = Field(pattern="^(good|minor_defect|damaged)$")
    inspection_outcome: str = Field(pattern="^(resellable|refurbish|scrap)$")
    resellable_quantity: int = Field(ge=0)
    expected_resale_date: Optional[date] = None
    restock_now: bool = False


@router.get("/overview")
def seller_overview(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    return {
        "metrics": get_overview_metrics(db),
        "trends": get_sales_trends(db, granularity="daily", days=30),
        "categories": get_category_performance(db),
        "top_products": get_top_products(db, limit=5),
    }


@router.get("/analytics/sales")
def seller_sales_analytics(
    granularity: str = Query(default="daily", pattern="^(daily|weekly|monthly)$"),
    days: int = Query(default=90, ge=7, le=365),
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    customer_days = {"daily": 1, "weekly": 7, "monthly": 30}[granularity]
    return {
        "top_products": get_top_products(db, limit=10, days=days),
        "bottom_products": get_bottom_products(db, limit=10, days=days),
        "categories": get_category_performance(db),
        "trends": get_sales_trends(db, granularity=granularity, days=days),
        "customers": get_customer_analytics(db, days=customer_days),
    }


@router.post("/analytics/import")
async def import_hadoop_analytics(
    file: UploadFile = File(...),
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5 MB)")
    try:
        batch = import_hadoop_sales_data(db, file.filename, content)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "batch_id": batch.id,
        "source_name": batch.source_name,
        "records_count": batch.records_count,
        "status": batch.status,
        "summary": batch.summary_json,
    }


@router.get("/analytics/imports")
def list_import_batches(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    batches = db.query(ImportBatch).order_by(desc(ImportBatch.imported_at)).limit(20).all()
    return [
        {
            "id": b.id,
            "source_name": b.source_name,
            "file_format": b.file_format,
            "records_count": b.records_count,
            "status": b.status,
            "summary": b.summary_json,
            "imported_at": b.imported_at.isoformat(),
        }
        for b in batches
    ]


@router.post("/forecasting/run")
def trigger_forecast(horizon_days: int = Query(default=7, ge=1, le=30), _seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    run = run_demand_forecast(db, horizon_days=horizon_days)
    return {"run_id": run.id, "model_name": run.model_name, "mae": run.mae, "wape": run.wape}


@router.get("/forecasting")
def get_forecasts(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    run = db.query(ForecastRun).order_by(desc(ForecastRun.created_at)).first()
    if not run:
        run = run_demand_forecast(db, horizon_days=7)

    results = (
        db.query(ForecastResult)
        .options(joinedload(ForecastResult.product).joinedload(Product.category))
        .filter(ForecastResult.run_id == run.id)
        .order_by(desc(ForecastResult.forecast_units))
        .all()
    )
    return {
        "run": {
            "id": run.id,
            "model_name": run.model_name,
            "model_version": run.model_version,
            "horizon_days": run.horizon_days,
            "mae": run.mae,
            "wape": run.wape,
            "baseline_mae": run.baseline_mae,
            "notes": run.notes,
            "created_at": run.created_at.isoformat(),
        },
        "results": [
            {
                "product_id": r.product_id,
                "name": r.product.name,
                "sku": r.product.sku,
                "category": r.product.category.name if r.product.category else "",
                "current_stock": r.product.stock_quantity,
                "forecast_units": r.forecast_units,
                "low_stock_risk": r.product.stock_quantity < r.forecast_units,
                "data_sufficiency": r.data_sufficiency,
                "explanation": r.explanation,
                "daily_breakdown": r.daily_breakdown_json,
            }
            for r in results
        ],
    }


@router.get("/returns")
def seller_returns(status: Optional[str] = None, _seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    return {
        "analytics": get_return_analytics(db),
        "returns": list_returns(db, status_filter=status),
    }


@router.post("/returns")
def seller_create_return(payload: ReturnCreatePayload, _seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    try:
        req = create_return_request(db, payload.order_id, payload.product_id, payload.quantity, payload.reason, payload.notes)
        return {"id": req.id, "status": req.status}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/returns/items/{return_item_id}/inspect")
def seller_inspect_return_item(
    return_item_id: int,
    payload: ReturnInspectPayload,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    try:
        ritem = inspect_return_item(
            db=db,
            return_item_id=return_item_id,
            condition=payload.condition,
            inspection_outcome=payload.inspection_outcome,
            resellable_quantity=payload.resellable_quantity,
            expected_resale_date=payload.expected_resale_date,
            restock_now=payload.restock_now,
        )
        return {
            "id": ritem.id,
            "condition": ritem.condition,
            "inspection_outcome": ritem.inspection_outcome,
            "resellable_quantity": ritem.resellable_quantity,
            "restocked_to_inventory": ritem.restocked_to_inventory,
        }
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/returns/predictions")
def seller_return_predictions(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    return train_and_predict_return_risk(db)


@router.get("/inventory/recommendations")
def seller_inventory_recommendations(_seller: User = Depends(require_seller), db: Session = Depends(get_db)):
    return {"items": generate_inventory_recommendations(db)}


@router.get("/inventory/recommendations/{product_id}")
def seller_product_stock_plan(
    product_id: int,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    plan = get_product_stock_plan(db, product_id)
    if not plan:
        raise HTTPException(status_code=404, detail="Product not found")
    return plan


@router.post("/inventory/simulate")
def seller_inventory_simulate(payload: SimulationRequest, _seller: User = Depends(require_seller)):
    calc = calculate_replenishment(
        forecast_demand=payload.forecast_demand,
        current_stock=payload.current_stock,
        safety_stock=payload.safety_stock,
        inbound_units=payload.inbound_units,
        expected_resellable_returns=payload.expected_resellable_returns,
    )
    return {**payload.model_dump(), **calc}
