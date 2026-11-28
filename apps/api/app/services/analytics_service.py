import csv
import io
import json
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List

from sqlalchemy import asc, desc, func
from sqlalchemy.orm import Session

from app.models.catalog import Category, Product
from app.models.commerce import Order, OrderItem
from app.models.intelligence import ImportBatch, ReturnRequest, SalesAggregate


def get_overview_metrics(db: Session) -> Dict[str, Any]:
    valid_orders = db.query(Order).filter(Order.status != "cancelled")
    total_orders = valid_orders.count()
    total_revenue = float(
        db.query(func.coalesce(func.sum(Order.total_amount), 0))
        .filter(Order.status != "cancelled")
        .scalar()
        or 0
    )
    units_sold = int(
        db.query(func.coalesce(func.sum(OrderItem.quantity), 0))
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled")
        .scalar()
        or 0
    )
    active_products = db.query(Product).filter(Product.is_active == True).count()
    available_inventory = int(
        db.query(func.coalesce(func.sum(Product.stock_quantity), 0))
        .filter(Product.is_active == True)
        .scalar()
        or 0
    )
    low_stock_products = (
        db.query(Product)
        .filter(Product.is_active == True, Product.stock_quantity <= Product.reorder_point)
        .count()
    )
    pending_orders = db.query(Order).filter(Order.status.in_(["placed", "confirmed", "packed"])).count()
    return_requests = db.query(ReturnRequest).count()

    return {
        "total_revenue": round(total_revenue, 2),
        "total_orders": total_orders,
        "units_sold": units_sold,
        "active_products": active_products,
        "available_inventory": available_inventory,
        "low_stock_products": low_stock_products,
        "pending_orders": pending_orders,
        "return_requests": return_requests,
    }


def get_top_products(db: Session, limit: int = 10, days: int = 90) -> List[Dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (
        db.query(
            Product.id,
            Product.name,
            Product.sku,
            Product.slug,
            Category.name.label("category_name"),
            Product.price,
            Product.stock_quantity,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
            func.count(func.distinct(OrderItem.order_id)).label("order_count"),
        )
        .join(Category, Product.category_id == Category.id)
        .outerjoin(OrderItem, OrderItem.product_id == Product.id)
        .outerjoin(Order, (OrderItem.order_id == Order.id) & (Order.status != "cancelled") & (Order.created_at >= cutoff))
        .filter(Product.is_active == True)
        .group_by(Product.id, Category.name)
        .order_by(desc("units_sold"), desc("revenue"))
        .limit(limit)
        .all()
    )
    return [
        {
            "product_id": r.id,
            "name": r.name,
            "sku": r.sku,
            "slug": r.slug,
            "category": r.category_name,
            "price": float(r.price),
            "stock_quantity": r.stock_quantity,
            "units_sold": int(r.units_sold),
            "revenue": round(float(r.revenue), 2),
            "order_count": int(r.order_count),
        }
        for r in rows
    ]


def get_bottom_products(db: Session, limit: int = 10, days: int = 90) -> List[Dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (
        db.query(
            Product.id,
            Product.name,
            Product.sku,
            Product.slug,
            Category.name.label("category_name"),
            Product.price,
            Product.stock_quantity,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
            func.count(func.distinct(OrderItem.order_id)).label("order_count"),
        )
        .join(Category, Product.category_id == Category.id)
        .outerjoin(OrderItem, OrderItem.product_id == Product.id)
        .outerjoin(Order, (OrderItem.order_id == Order.id) & (Order.status != "cancelled") & (Order.created_at >= cutoff))
        .filter(Product.is_active == True)
        .group_by(Product.id, Category.name)
        .order_by(asc("units_sold"), desc(Product.stock_quantity))
        .limit(limit)
        .all()
    )
    return [
        {
            "product_id": r.id,
            "name": r.name,
            "sku": r.sku,
            "slug": r.slug,
            "category": r.category_name,
            "price": float(r.price),
            "stock_quantity": r.stock_quantity,
            "units_sold": int(r.units_sold),
            "revenue": round(float(r.revenue), 2),
            "order_count": int(r.order_count),
            "excess_inventory_flag": r.stock_quantity > 40 and int(r.units_sold) < 10,
        }
        for r in rows
    ]


def get_category_performance(db: Session) -> List[Dict[str, Any]]:
    rows = (
        db.query(
            Category.id,
            Category.name,
            Category.slug,
            func.coalesce(func.sum(OrderItem.quantity), 0).label("units_sold"),
            func.coalesce(func.sum(OrderItem.line_total), 0).label("revenue"),
            func.count(func.distinct(OrderItem.order_id)).label("order_count"),
        )
        .outerjoin(Product, Product.category_id == Category.id)
        .outerjoin(OrderItem, OrderItem.product_id == Product.id)
        .outerjoin(Order, (OrderItem.order_id == Order.id) & (Order.status != "cancelled"))
        .group_by(Category.id)
        .order_by(desc("revenue"))
        .all()
    )
    total_rev = sum(float(r.revenue) for r in rows) or 1.0
    return [
        {
            "category_id": r.id,
            "category": r.name,
            "slug": r.slug,
            "units_sold": int(r.units_sold),
            "revenue": round(float(r.revenue), 2),
            "order_count": int(r.order_count),
            "revenue_share_pct": round((float(r.revenue) / total_rev) * 100.0, 1),
        }
        for r in rows
    ]


def get_sales_trends(db: Session, granularity: str = "daily", days: int = 30) -> List[Dict[str, Any]]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    orders = (
        db.query(Order)
        .filter(Order.status != "cancelled", Order.created_at >= cutoff)
        .order_by(Order.created_at.asc())
        .all()
    )
    buckets: Dict[str, Dict[str, Any]] = {}
    for o in orders:
        dt = o.created_at
        if granularity == "monthly":
            key = dt.strftime("%Y-%m")
        elif granularity == "weekly":
            iso_year, iso_week, _ = dt.isocalendar()
            key = f"{iso_year}-W{iso_week:02d}"
        else:
            key = dt.strftime("%Y-%m-%d")

        if key not in buckets:
            buckets[key] = {"period": key, "revenue": 0.0, "orders": 0, "units": 0}
        buckets[key]["revenue"] += float(o.total_amount)
        buckets[key]["orders"] += 1
        buckets[key]["units"] += sum(i.quantity for i in o.items)

    return [
        {**v, "revenue": round(v["revenue"], 2)}
        for v in sorted(buckets.values(), key=lambda x: x["period"])
    ]


def get_customer_analytics(db: Session, days: int | None = None) -> Dict[str, Any]:
    query = db.query(
        Order.customer_email,
        func.count(Order.id).label("order_count"),
        func.sum(Order.total_amount).label("total_spent"),
    ).filter(Order.status != "cancelled")
    if days is not None:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        query = query.filter(Order.created_at >= cutoff)
    rows = query.group_by(Order.customer_email).all()
    unique_customers = len(rows)
    repeat_customers = sum(1 for r in rows if int(r.order_count) > 1)
    total_orders = sum(int(r.order_count) for r in rows)
    total_rev = sum(float(r.total_spent) for r in rows)
    aov = round(total_rev / total_orders, 2) if total_orders else 0.0
    freq = round(total_orders / unique_customers, 2) if unique_customers else 0.0
    return {
        "unique_customers": unique_customers,
        "repeat_customers": repeat_customers,
        "repeat_rate_pct": round((repeat_customers / unique_customers) * 100, 1) if unique_customers else 0.0,
        "average_order_value": aov,
        "purchasing_frequency": freq,
    }


def import_hadoop_sales_data(db: Session, filename: str, content_bytes: bytes) -> ImportBatch:
    text = content_bytes.decode("utf-8-sig")
    ext = filename.lower().split(".")[-1]
    records: List[Dict[str, Any]] = []

    if ext == "json":
        parsed = json.loads(text)
        if not isinstance(parsed, list):
            raise ValueError("JSON import must be a list of aggregate objects")
        records = parsed
    elif ext == "csv":
        reader = csv.DictReader(io.StringIO(text))
        records = list(reader)
    else:
        raise ValueError("Unsupported file format. Upload .csv or .json")

    required = {"sku", "product_name", "category_name", "period_date", "units_sold", "revenue"}
    validated: List[SalesAggregate] = []
    batch = ImportBatch(
        source_name=filename,
        file_format=ext,
        records_count=0,
        status="processing",
        summary_json={},
    )
    db.add(batch)
    db.flush()

    total_units = 0
    total_revenue = Decimal("0.00")
    for idx, row in enumerate(records, start=1):
        missing = required - set(row.keys())
        if missing:
            raise ValueError(f"Row {idx} missing required fields: {', '.join(sorted(missing))}")
        units = int(row["units_sold"])
        rev = Decimal(str(row["revenue"]))
        pdate = date.fromisoformat(str(row["period_date"])[:10])
        ocount = int(row.get("order_count") or 1)
        validated.append(
            SalesAggregate(
                batch_id=batch.id,
                sku=str(row["sku"]).strip(),
                product_name=str(row["product_name"]).strip(),
                category_name=str(row["category_name"]).strip(),
                period_date=pdate,
                units_sold=units,
                revenue=rev,
                order_count=ocount,
                source="hadoop_import",
            )
        )
        total_units += units
        total_revenue += rev

    db.add_all(validated)
    batch.records_count = len(validated)
    batch.status = "completed"
    batch.summary_json = {
        "total_units": total_units,
        "total_revenue": float(total_revenue),
        "note": "Imported aggregate Hadoop/Hive records; raw line-item orders were not fabricated.",
    }
    db.commit()
    db.refresh(batch)
    return batch
