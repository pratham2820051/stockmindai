import math
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score
from sklearn.model_selection import train_test_split
from sqlalchemy import desc, func
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Category, Product
from app.models.commerce import InventoryMovement, Order, OrderItem
from app.models.intelligence import ReturnItem, ReturnPrediction, ReturnRequest


def get_return_analytics(db: Session) -> Dict[str, Any]:
    total_returns = db.query(ReturnRequest).count()
    pending_inspections = db.query(ReturnRequest).filter(ReturnRequest.status.in_(["requested", "inspecting"])).count()
    total_resellable_pending_restock = int(
        db.query(func.coalesce(func.sum(ReturnItem.resellable_quantity), 0))
        .filter(ReturnItem.restocked_to_inventory == False, ReturnItem.inspection_outcome == "resellable")
        .scalar()
        or 0
    )

    # Reason breakdown
    reasons_raw = db.query(ReturnRequest.reason).all()
    reason_counts = Counter(r[0] for r in reasons_raw)
    common_reasons = [{"reason": k, "count": v} for k, v in reason_counts.most_common(6)]

    # Product-wise return rates
    sold_rows = (
        db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("sold"))
        .join(Order, OrderItem.order_id == Order.id)
        .filter(Order.status != "cancelled")
        .group_by(OrderItem.product_id)
        .all()
    )
    sold_map = {r.product_id: int(r.sold) for r in sold_rows}

    ret_rows = (
        db.query(
            ReturnItem.product_id,
            func.coalesce(func.sum(ReturnItem.quantity), 0).label("returned"),
            func.coalesce(func.sum(ReturnItem.resellable_quantity), 0).label("resellable"),
        )
        .group_by(ReturnItem.product_id)
        .all()
    )
    ret_map = {r.product_id: (int(r.returned), int(r.resellable)) for r in ret_rows}

    products = db.query(Product).options(joinedload(Product.category)).filter(Product.is_active == True).all()
    product_rates: List[Dict[str, Any]] = []
    for p in products:
        sold = sold_map.get(p.id, 0)
        returned, resellable = ret_map.get(p.id, (0, 0))
        if returned == 0 and sold == 0:
            continue
        rate = round((returned / sold) * 100.0, 1) if sold > 0 else 0.0
        product_rates.append(
            {
                "product_id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category.name if p.category else "",
                "units_sold": sold,
                "units_returned": returned,
                "resellable_units": resellable,
                "return_rate_pct": rate,
            }
        )

    product_rates.sort(key=lambda x: (-x["return_rate_pct"], -x["units_returned"]))
    high_return_products = [p for p in product_rates if p["return_rate_pct"] >= 10.0][:10]

    return {
        "total_returns": total_returns,
        "pending_inspections": pending_inspections,
        "resellable_pending_restock": total_resellable_pending_restock,
        "common_reasons": common_reasons,
        "product_return_rates": product_rates[:15],
        "high_return_products": high_return_products,
    }


def list_returns(db: Session, status_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    from app.services.returns_exchange_service import serialize_return_request

    q = db.query(ReturnRequest).options(
        joinedload(ReturnRequest.order),
        joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
        joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
    )
    if status_filter:
        q = q.filter(ReturnRequest.status == status_filter)
    rows = q.order_by(desc(ReturnRequest.requested_at)).all()
    return [serialize_return_request(r) for r in rows]


def create_return_request(
    db: Session, order_id: int, product_id: int, quantity: int, reason: str, notes: str = ""
) -> ReturnRequest:
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise ValueError("Order not found")
    item = db.query(OrderItem).filter(OrderItem.order_id == order_id, OrderItem.product_id == product_id).first()
    if not item:
        raise ValueError("Product not found in this order")
    if quantity < 1 or quantity > item.quantity:
        raise ValueError(f"Return quantity must be between 1 and {item.quantity}")

    req = ReturnRequest(
        order_id=order_id,
        reason=reason,
        status="requested",
        notes=notes,
        is_demo_data=False,
    )
    db.add(req)
    db.flush()
    db.add(
        ReturnItem(
            return_id=req.id,
            product_id=product_id,
            quantity=quantity,
            condition="pending_inspection",
            inspection_outcome="pending",
            resellable_quantity=0,
            expected_resale_date=date.today() + timedelta(days=3),
            restocked_to_inventory=False,
        )
    )
    db.commit()
    db.refresh(req)
    return req


def inspect_return_item(
    db: Session,
    return_item_id: int,
    condition: str,
    inspection_outcome: str,
    resellable_quantity: int,
    expected_resale_date: Optional[date] = None,
    restock_now: bool = False,
) -> ReturnItem:
    ritem = (
        db.query(ReturnItem)
        .options(joinedload(ReturnItem.return_request))
        .filter(ReturnItem.id == return_item_id)
        .first()
    )
    if not ritem:
        raise ValueError("Return item not found")
    if resellable_quantity < 0 or resellable_quantity > ritem.quantity:
        raise ValueError(f"Resellable quantity must be between 0 and {ritem.quantity}")

    ritem.condition = condition
    ritem.inspection_outcome = inspection_outcome
    ritem.resellable_quantity = resellable_quantity if inspection_outcome == "resellable" else 0
    ritem.expected_resale_date = expected_resale_date or date.today()

    req = ritem.return_request
    req.inspected_at = datetime.now(timezone.utc)
    req.status = "inspected"

    if restock_now and ritem.inspection_outcome == "resellable" and ritem.resellable_quantity > 0:
        if not ritem.restocked_to_inventory:
            product = db.query(Product).filter(Product.id == ritem.product_id).with_for_update().first()
            if product:
                product.stock_quantity += ritem.resellable_quantity
                db.add(
                    InventoryMovement(
                        product_id=product.id,
                        movement_type="return_resellable",
                        quantity_delta=ritem.resellable_quantity,
                        reference_type="return_item",
                        reference_id=str(ritem.id),
                        note=f"Inspected return restocked ({ritem.resellable_quantity} units)",
                    )
                )
            ritem.restocked_to_inventory = True
            req.status = "restocked"

    db.commit()
    db.refresh(ritem)
    return ritem


def train_and_predict_return_risk(db: Session) -> Dict[str, Any]:
    analytics = get_return_analytics(db)
    rates_map = {r["product_id"]: r for r in analytics["product_return_rates"]}
    products = db.query(Product).options(joinedload(Product.category)).filter(Product.is_active == True).all()

    # Build feature matrix from product attributes & historical/demo return rates
    X = []
    y = []
    for p in products:
        r_info = rates_map.get(p.id, {"return_rate_pct": 4.0, "units_sold": 10, "units_returned": 0})
        rate = r_info["return_rate_pct"]
        price = float(p.price)
        cat_id = p.category_id
        sold = r_info["units_sold"]
        X.append([price, cat_id, sold, rate])
        y.append(1 if rate >= 12.0 else 0)

    X_arr = np.array(X, dtype=float)
    y_arr = np.array(y, dtype=int)

    precision_val = None
    recall_val = None
    model_label = "LogisticRegression (Demo/Simulated Labelled Data)"
    limitation = (
        "Trained on demo/simulated store return rates. Do not treat as real-world production predictive performance."
    )

    probs = np.zeros(len(products), dtype=float)
    if len(products) >= 12 and len(set(y_arr)) >= 2:
        X_train, X_test, y_train, y_test = train_test_split(
            X_arr, y_arr, test_size=0.3, random_state=42, stratify=y_arr
        )
        clf = LogisticRegression(max_iter=500, random_state=42)
        clf.fit(X_train, y_train)
        test_preds = clf.predict(X_test)
        precision_val = round(float(precision_score(y_test, test_preds, zero_division=0)), 3)
        recall_val = round(float(recall_score(y_test, test_preds, zero_division=0)), 3)
        probs = clf.predict_proba(X_arr)[:, 1]
    else:
        model_label = "HeuristicBaseline (Simulated)"
        probs = np.clip(X_arr[:, 3] / 30.0, 0.05, 0.95)

    # Clear previous predictions and store fresh ones
    db.query(ReturnPrediction).delete()
    predictions_out = []

    for idx, p in enumerate(products):
        score = round(float(probs[idx]), 3)
        level = "high" if score >= 0.6 else ("medium" if score >= 0.3 else "low")
        r_info = rates_map.get(p.id, {"return_rate_pct": 0.0})
        reasons = []
        actions = []
        if r_info["return_rate_pct"] >= 12.0:
            reasons.append(f"Elevated historical return rate ({r_info['return_rate_pct']}%)")
            actions.append("Add detailed garment measurements and fit guide to product page")
            actions.append("Add high-resolution fabric close-up and true-color photos")
        elif float(p.price) >= 2000:
            reasons.append("Higher price point increases buyer fit sensitivity")
            actions.append("Clarify care instructions and fabric composition in specifications")
        else:
            reasons.append("Normal category baseline return risk")
            actions.append("Maintain accurate size availability and packaging quality")

        pred = ReturnPrediction(
            product_id=p.id,
            risk_score=score,
            risk_level=level,
            model_label=model_label,
            is_simulated=True,
            top_reasons_json=reasons,
            recommended_actions_json=actions,
        )
        db.add(pred)
        predictions_out.append(
            {
                "product_id": p.id,
                "name": p.name,
                "sku": p.sku,
                "category": p.category.name if p.category else "",
                "risk_score": score,
                "risk_level": level,
                "model_label": model_label,
                "is_simulated": True,
                "top_reasons": reasons,
                "recommended_actions": actions,
            }
        )

    db.commit()
    predictions_out.sort(key=lambda x: -x["risk_score"])
    return {
        "model_label": model_label,
        "is_simulated": True,
        "precision": precision_val,
        "recall": recall_val,
        "limitation": limitation,
        "predictions": predictions_out,
    }
