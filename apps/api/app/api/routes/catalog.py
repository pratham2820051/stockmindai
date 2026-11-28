import re
from decimal import Decimal
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import asc, desc, func, or_
from sqlalchemy.orm import Session, joinedload

from app.api.deps import require_seller
from app.database.session import get_db
from app.models.catalog import Category, Product, ProductImage
from app.models.commerce import InventoryMovement, OrderItem
from app.models.user import User
from app.schemas.catalog import CategoryOut, ProductCreate, ProductListResponse, ProductOut, ProductUpdate

router = APIRouter(prefix="/catalog", tags=["catalog"])


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", value.lower()).strip("-")
    return slug or "product"


def _to_product_out(p: Product) -> ProductOut:
    return ProductOut(
        id=p.id,
        category_id=p.category_id,
        category_name=p.category.name if p.category else "",
        category_slug=p.category.slug if p.category else "",
        name=p.name,
        slug=p.slug,
        sku=p.sku,
        description=p.description,
        specifications=p.specifications,
        price=p.price,
        compare_at_price=p.compare_at_price,
        stock_quantity=p.stock_quantity,
        reorder_point=p.reorder_point,
        lead_time_days=p.lead_time_days,
        safety_stock=p.safety_stock,
        inbound_stock=p.inbound_stock,
        is_active=p.is_active,
        is_featured=p.is_featured,
        is_demo_data=p.is_demo_data,
        images=sorted(p.images, key=lambda i: i.sort_order),
        variants=p.variants,
    )


@router.get("/categories", response_model=list[CategoryOut])
def list_categories(db: Session = Depends(get_db)):
    return db.query(Category).order_by(Category.name.asc()).all()


@router.get("/products", response_model=ProductListResponse)
def list_products(
    search: Optional[str] = None,
    category: Optional[str] = None,
    min_price: Optional[Decimal] = None,
    max_price: Optional[Decimal] = None,
    featured: Optional[bool] = None,
    sort: str = Query(default="popular", pattern="^(popular|price_asc|price_desc|newest)$"),
    include_inactive: bool = False,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=16, ge=1, le=100),
    db: Session = Depends(get_db),
):
    q = db.query(Product).options(
        joinedload(Product.category),
        joinedload(Product.images),
        joinedload(Product.variants),
    )

    if not include_inactive:
        q = q.filter(Product.is_active == True)

    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Product.name.ilike(term),
                Product.description.ilike(term),
                Product.sku.ilike(term),
            )
        )

    if category:
        q = q.join(Category).filter(Category.slug == category)

    if min_price is not None:
        q = q.filter(Product.price >= min_price)
    if max_price is not None:
        q = q.filter(Product.price <= max_price)
    if featured is not None:
        q = q.filter(Product.is_featured == featured)

    total = q.count()

    if sort == "price_asc":
        q = q.order_by(asc(Product.price))
    elif sort == "price_desc":
        q = q.order_by(desc(Product.price))
    elif sort == "newest":
        q = q.order_by(desc(Product.created_at))
    else:
        sales_sub = (
            db.query(OrderItem.product_id, func.coalesce(func.sum(OrderItem.quantity), 0).label("units"))
            .group_by(OrderItem.product_id)
            .subquery()
        )
        q = q.outerjoin(sales_sub, Product.id == sales_sub.c.product_id).order_by(
            desc(func.coalesce(sales_sub.c.units, 0)), desc(Product.is_featured), asc(Product.id)
        )

    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return ProductListResponse(
        items=[_to_product_out(p) for p in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/products/{slug}", response_model=ProductOut)
def get_product(slug: str, db: Session = Depends(get_db)):
    p = (
        db.query(Product)
        .options(joinedload(Product.category), joinedload(Product.images), joinedload(Product.variants))
        .filter(Product.slug == slug)
        .first()
    )
    if not p:
        raise HTTPException(status_code=404, detail="Product not found")
    return _to_product_out(p)


@router.post("/products", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
def create_product(
    payload: ProductCreate,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    if db.query(Product).filter(Product.sku == payload.sku).first():
        raise HTTPException(status_code=400, detail="SKU already exists")
    cat = db.query(Category).filter(Category.id == payload.category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")

    base_slug = _slugify(payload.name)
    slug = base_slug
    idx = 1
    while db.query(Product).filter(Product.slug == slug).first():
        idx += 1
        slug = f"{base_slug}-{idx}"

    product = Product(
        category_id=payload.category_id,
        name=payload.name,
        slug=slug,
        sku=payload.sku,
        description=payload.description,
        specifications=payload.specifications,
        price=payload.price,
        compare_at_price=payload.compare_at_price,
        cost_price=payload.cost_price,
        stock_quantity=payload.stock_quantity,
        reorder_point=payload.reorder_point,
        lead_time_days=payload.lead_time_days,
        safety_stock=payload.safety_stock,
        inbound_stock=payload.inbound_stock,
        is_active=payload.is_active,
        is_featured=payload.is_featured,
        is_demo_data=False,
    )
    db.add(product)
    db.flush()

    if payload.image_url:
        db.add(ProductImage(product_id=product.id, url=payload.image_url, alt_text=product.name, sort_order=0))
    if payload.stock_quantity > 0:
        db.add(
            InventoryMovement(
                product_id=product.id,
                movement_type="restock",
                quantity_delta=payload.stock_quantity,
                reference_type="product_create",
                reference_id=str(product.id),
                note="Initial stock",
            )
        )
    db.commit()
    return get_product(product.slug, db)


@router.patch("/products/{product_id}", response_model=ProductOut)
def update_product(
    product_id: int,
    payload: ProductUpdate,
    _seller: User = Depends(require_seller),
    db: Session = Depends(get_db),
):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    old_stock = product.stock_quantity
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(product, k, v)

    if "stock_quantity" in data and data["stock_quantity"] != old_stock:
        delta = data["stock_quantity"] - old_stock
        db.add(
            InventoryMovement(
                product_id=product.id,
                movement_type="adjustment",
                quantity_delta=delta,
                reference_type="seller_edit",
                reference_id=str(product.id),
                note=f"Manual stock update ({old_stock} -> {data['stock_quantity']})",
            )
        )

    db.commit()
    return get_product(product.slug, db)
