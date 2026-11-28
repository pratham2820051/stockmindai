from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, EmailStr, Field


class CartItemAdd(BaseModel):
    product_id: int
    variant_id: Optional[int] = None
    quantity: int = Field(ge=1, le=50, default=1)


class CartItemUpdate(BaseModel):
    quantity: int = Field(ge=0, le=50)


class CartItemOut(BaseModel):
    id: int
    product_id: int
    variant_id: Optional[int] = None
    product_name: str
    product_slug: str
    sku: str
    size: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    available_stock: int
    image_url: str = ""


class CartOut(BaseModel):
    id: int
    items: List[CartItemOut]
    item_count: int
    subtotal: Decimal


class CheckoutItemInput(BaseModel):
    product_id: int
    variant_id: Optional[int] = None
    quantity: int = Field(ge=1, le=50)


class CheckoutRequest(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    customer_email: EmailStr
    customer_phone: str = Field(min_length=8, max_length=20)
    shipping_address: str = Field(min_length=8, max_length=500)
    payment_method: str = Field(default="demo_cod", pattern="^(demo_cod|demo_upi)$")
    idempotency_key: Optional[str] = Field(default=None, max_length=128)
    items: Optional[List[CheckoutItemInput]] = None


class OrderItemOut(BaseModel):
    id: int
    product_id: int
    product_name: str
    sku: str
    size: str
    unit_price: Decimal
    quantity: int
    line_total: Decimal
    image_url: str = ""
    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: int
    order_number: str
    customer_name: str
    customer_email: str
    customer_phone: str
    shipping_address: str
    status: str
    payment_status: str
    subtotal: Decimal
    shipping_fee: Decimal
    total_amount: Decimal
    is_demo_data: bool
    created_at: datetime
    items: List[OrderItemOut] = []
    model_config = {"from_attributes": True}


class OrderStatusUpdate(BaseModel):
    status: str = Field(pattern="^(placed|confirmed|packed|shipped|delivered|cancelled)$")
    payment_status: Optional[str] = Field(default=None, pattern="^(cod_pending|paid|refunded)$")
