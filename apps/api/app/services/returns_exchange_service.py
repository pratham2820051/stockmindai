from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Dict, List, Optional
from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.models.catalog import Product, ProductVariant
from app.models.commerce import InventoryMovement, Order, OrderItem
from app.models.intelligence import ReturnItem, ReturnRequest
from app.services.inventory_service import generate_inventory_recommendations

DEMO_RETURN_WINDOW_DAYS = 14


def _append_history(req: ReturnRequest, status_label: str, actor: str, note: str = "") -> None:
    hist = list(req.status_history_json or [])
    hist.append(
        {
            "status": status_label,
            "actor": actor,
            "note": note,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    req.status_history_json = hist


def serialize_return_request(r: ReturnRequest) -> Dict[str, Any]:
    return {
        "id": r.id,
        "order_id": r.order_id,
        "order_number": r.order.order_number if r.order else f"ORD-{r.order_id}",
        "request_type": r.request_type,
        "reason": r.reason,
        "status": r.status,
        "requested_at": r.requested_at.isoformat(),
        "received_at": r.received_at.isoformat() if r.received_at else None,
        "inspected_at": r.inspected_at.isoformat() if r.inspected_at else None,
        "completed_at": r.completed_at.isoformat() if r.completed_at else None,
        "notes": r.notes,
        "customer_notes": r.customer_notes,
        "image_urls": r.image_urls_json or [],
        "seller_decision_reason": r.seller_decision_reason,
        "mock_refund_status": r.mock_refund_status,
        "mock_refund_amount": float(r.mock_refund_amount),
        "exchange_status": r.exchange_status,
        "status_history": r.status_history_json or [],
        "is_demo_data": r.is_demo_data,
        "items": [
            {
                "id": it.id,
                "product_id": it.product_id,
                "product_name": it.product.name if it.product else "",
                "sku": it.product.sku if it.product else "",
                "quantity": it.quantity,
                "condition": it.condition,
                "inspection_outcome": it.inspection_outcome,
                "resellable_quantity": it.resellable_quantity,
                "expected_resale_date": it.expected_resale_date.isoformat() if it.expected_resale_date else None,
                "restocked_to_inventory": it.restocked_to_inventory,
                "replacement_product_id": it.replacement_product_id,
                "replacement_product_name": it.replacement_product.name if it.replacement_product else None,
                "replacement_variant_id": it.replacement_variant_id,
                "replacement_reserved": it.replacement_reserved,
            }
            for it in r.items
        ],
    }


def submit_customer_return_or_exchange(
    db: Session,
    user_id: int,
    order_id: int,
    product_id: int,
    quantity: int,
    request_type: str,
    reason: str,
    customer_notes: str = "",
    image_urls: Optional[List[str]] = None,
    replacement_product_id: Optional[int] = None,
    replacement_variant_id: Optional[int] = None,
    idempotency_key: Optional[str] = None,
) -> ReturnRequest:
    if idempotency_key:
        existing = (
            db.query(ReturnRequest)
            .options(joinedload(ReturnRequest.order), joinedload(ReturnRequest.items).joinedload(ReturnItem.product))
            .filter(ReturnRequest.idempotency_key == idempotency_key)
            .first()
        )
        if existing:
            return existing

    order = db.query(Order).filter(Order.id == order_id, Order.user_id == user_id).first()
    if not order:
        raise ValueError("Order not found for this customer")
    if order.status != "delivered":
        raise ValueError("Only delivered orders are eligible for return or exchange")

    age_days = (datetime.now(timezone.utc) - order.created_at).days
    if age_days > DEMO_RETURN_WINDOW_DAYS:
        raise ValueError(f"Return window ({DEMO_RETURN_WINDOW_DAYS} days) has expired for this order")

    order_item = (
        db.query(OrderItem)
        .filter(OrderItem.order_id == order_id, OrderItem.product_id == product_id)
        .first()
    )
    if not order_item:
        raise ValueError("Selected item does not belong to this order")
    if quantity < 1 or quantity > order_item.quantity:
        raise ValueError(f"Quantity must be between 1 and {order_item.quantity}")

    if request_type == "exchange":
        rep_pid = replacement_product_id or product_id
        rep_prod = db.query(Product).filter(Product.id == rep_pid, Product.is_active == True).first()
        if not rep_prod or rep_prod.stock_quantity < quantity:
            raise ValueError("Requested replacement item is out of stock")
        if replacement_variant_id:
            rep_var = (
                db.query(ProductVariant)
                .filter(ProductVariant.id == replacement_variant_id, ProductVariant.product_id == rep_pid)
                .first()
            )
            if not rep_var or rep_var.stock_quantity < quantity:
                raise ValueError("Requested replacement size/variant is out of stock")
    else:
        rep_pid = None

    req = ReturnRequest(
        order_id=order_id,
        user_id=user_id,
        request_type=request_type,
        reason=reason,
        status="requested",
        customer_notes=customer_notes,
        image_urls_json=image_urls or [],
        mock_refund_status="pending_mock" if request_type == "return" else "not_applicable",
        mock_refund_amount=(order_item.unit_price * quantity) if request_type == "return" else Decimal("0.00"),
        exchange_status="requested" if request_type == "exchange" else "none",
        idempotency_key=idempotency_key,
        is_demo_data=False,
    )
    _append_history(req, "requested", "customer", f"{request_type.title()} requested: {reason}")
    db.add(req)
    db.flush()

    db.add(
        ReturnItem(
            return_id=req.id,
            product_id=product_id,
            order_item_id=order_item.id,
            quantity=quantity,
            condition="pending_inspection",
            inspection_outcome="pending",
            resellable_quantity=0,
            expected_resale_date=date.today() + timedelta(days=3),
            restocked_to_inventory=False,
            replacement_product_id=rep_pid,
            replacement_variant_id=replacement_variant_id if request_type == "exchange" else None,
            replacement_reserved=False,
        )
    )
    db.commit()
    return (
        db.query(ReturnRequest)
        .options(
            joinedload(ReturnRequest.order),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
        )
        .filter(ReturnRequest.id == req.id)
        .first()
    )


def list_customer_returns(db: Session, user_id: int) -> List[Dict[str, Any]]:
    rows = (
        db.query(ReturnRequest)
        .options(
            joinedload(ReturnRequest.order),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
        )
        .join(Order, ReturnRequest.order_id == Order.id)
        .filter(Order.user_id == user_id)
        .order_by(desc(ReturnRequest.requested_at))
        .all()
    )
    return [serialize_return_request(r) for r in rows]


def seller_decide_return(db: Session, return_id: int, decision: str, reason: str = "") -> ReturnRequest:
    req = (
        db.query(ReturnRequest)
        .options(joinedload(ReturnRequest.order), joinedload(ReturnRequest.items))
        .filter(ReturnRequest.id == return_id)
        .first()
    )
    if not req:
        raise ValueError("Return request not found")
    if req.status not in ("requested",):
        raise ValueError(f"Cannot {decision} a request in status '{req.status}'")

    if decision == "approve":
        req.status = "approved"
        req.seller_decision_reason = reason
        # NOTE: Approving a return does NOT increase sellable stock.
        # For exchanges, atomically reserve/deduct replacement inventory!
        if req.request_type == "exchange":
            for it in req.items:
                if not it.replacement_reserved and it.replacement_product_id:
                    rep_prod = (
                        db.query(Product)
                        .filter(Product.id == it.replacement_product_id)
                        .with_for_update()
                        .first()
                    )
                    if not rep_prod or rep_prod.stock_quantity < it.quantity:
                        raise ValueError("Insufficient stock for replacement item")
                    if it.replacement_variant_id:
                        rep_var = (
                            db.query(ProductVariant)
                            .filter(ProductVariant.id == it.replacement_variant_id)
                            .with_for_update()
                            .first()
                        )
                        if not rep_var or rep_var.stock_quantity < it.quantity:
                            raise ValueError("Insufficient stock for replacement variant")
                        rep_var.stock_quantity -= it.quantity
                    rep_prod.stock_quantity -= it.quantity
                    it.replacement_reserved = True
                    db.add(
                        InventoryMovement(
                            product_id=rep_prod.id,
                            variant_id=it.replacement_variant_id,
                            movement_type="exchange_out",
                            quantity_delta=-it.quantity,
                            reference_type="exchange",
                            reference_id=str(req.id),
                            note=f"Replacement reserved for exchange #{req.id}",
                        )
                    )
            req.exchange_status = "reserved"
        _append_history(req, "approved", "seller", reason or "Approved by seller")
    elif decision == "reject":
        req.status = "rejected"
        req.seller_decision_reason = reason
        req.mock_refund_status = "not_applicable"
        if req.request_type == "exchange":
            req.exchange_status = "rejected"
        _append_history(req, "rejected", "seller", reason or "Rejected by seller")
    else:
        raise ValueError("Invalid decision")

    db.commit()
    return (
        db.query(ReturnRequest)
        .options(
            joinedload(ReturnRequest.order),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
        )
        .filter(ReturnRequest.id == req.id)
        .first()
    )


def seller_mark_received(db: Session, return_id: int) -> ReturnRequest:
    req = db.query(ReturnRequest).filter(ReturnRequest.id == return_id).first()
    if not req:
        raise ValueError("Return request not found")
    if req.status not in ("approved", "requested"):
        raise ValueError(f"Cannot mark received from status '{req.status}'")
    req.status = "received"
    req.received_at = datetime.now(timezone.utc)
    _append_history(req, "received", "seller", "Returned item physically received")
    db.commit()
    return (
        db.query(ReturnRequest)
        .options(
            joinedload(ReturnRequest.order),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
        )
        .filter(ReturnRequest.id == req.id)
        .first()
    )


def seller_complete_return_or_exchange(
    db: Session,
    return_item_id: int,
    condition: str,
    inspection_outcome: str,
    resellable_quantity: int,
    complete_mock_refund: bool = True,
    dispatch_exchange: bool = True,
) -> ReturnRequest:
    ritem = (
        db.query(ReturnItem)
        .options(joinedload(ReturnItem.return_request))
        .filter(ReturnItem.id == return_item_id)
        .first()
    )
    if not ritem:
        raise ValueError("Return item not found")

    req = ritem.return_request
    if req.status not in ("received", "approved", "inspecting", "inspected", "requested"):
        raise ValueError(f"Cannot inspect item in status '{req.status}'")
    if resellable_quantity < 0 or resellable_quantity > ritem.quantity:
        raise ValueError(f"Resellable quantity must be between 0 and {ritem.quantity}")

    if not req.received_at:
        req.received_at = datetime.now(timezone.utc)
    req.inspected_at = datetime.now(timezone.utc)

    ritem.condition = condition
    ritem.inspection_outcome = inspection_outcome
    ritem.resellable_quantity = resellable_quantity if inspection_outcome == "resellable" else 0

    # Only physically received, inspected, and explicitly resellable units enter inventory ONCE
    if inspection_outcome == "resellable" and ritem.resellable_quantity > 0 and not ritem.restocked_to_inventory:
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
                    note=f"Inspected & verified resellable ({ritem.resellable_quantity} units)",
                )
            )
        ritem.restocked_to_inventory = True

    if req.request_type == "return" and complete_mock_refund:
        req.mock_refund_status = "mock_refunded"
    if req.request_type == "exchange" and dispatch_exchange:
        req.exchange_status = "completed"

    req.status = "completed"
    req.completed_at = datetime.now(timezone.utc)
    _append_history(
        req,
        "completed",
        "seller",
        f"Inspected ({condition}/{inspection_outcome}), resellable={ritem.resellable_quantity}",
    )
    db.commit()

    # Refresh return-aware inventory recommendations after completion
    generate_inventory_recommendations(db)

    return (
        db.query(ReturnRequest)
        .options(
            joinedload(ReturnRequest.order),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.product),
            joinedload(ReturnRequest.items).joinedload(ReturnItem.replacement_product),
        )
        .filter(ReturnRequest.id == req.id)
        .first()
    )
